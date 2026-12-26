// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "banc.h"

#include <atomic>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "bluetooth.h"
#include "esp_app_desc.h"
#include "esp_attr.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "lwip/sockets.h"

namespace banc {
static const char *TAG = "banc";
static constexpr uint16_t PORT = 5030;
static constexpr uint32_t OUBLI = 60000;         // ms without a word: nobody is there any more
static constexpr size_t PLACE = 16 * 1024, MOT = 96;
static constexpr int DBM = 20;                   // what the C6 sends at when nobody says anything
static std::atomic<bool> permis{false}, a_redemarrer{false}, a_garder{false};
static QueueHandle_t mots;
static uint8_t *tampon;
static bool touche, faible;                      // something is not as usual; the C6's strength neither

static int64_t us() { return esp_timer_get_time(); }

// ── From one start to the next ────────────────────────────────────────────
static RTC_NOINIT_ATTR uint32_t essai, contraire;          // anything at all after a power cut: the second says so
static constexpr uint32_t SIGNE = 0xb5000000;
reseau::Reception reception() {
  const uint32_t e = essai;
  const bool vrai = e == ~contraire && (e & 0xff000000) == SIGNE;
  essai = contraire = 0;
  if (!vrai) return {};
  return {(uint8_t)e, (uint8_t)(e >> 8), (uint8_t)(e >> 16)};
}

// ── Lines ─────────────────────────────────────────────────────────────────
static void limite(int c, int quoi, uint32_t ms) {
  const timeval t = {(time_t)(ms / 1000), (suseconds_t)(ms % 1000 * 1000)};
  setsockopt(c, SOL_SOCKET, quoi, &t, sizeof t);
}
static bool lit(int c, char *s, size_t place) {
  limite(c, SO_RCVTIMEO, 3000);
  for (size_t n = 0; n + 1 < place; n++) {       // one at a time: what follows the line is not ours to read
    if (recv(c, s + n, 1, 0) != 1) return false;
    if (s[n] == '\n') {
      s[n] = 0;
      return true;
    }
  }
  return false;
}
__attribute__((format(printf, 2, 3))) static void repond(int c, const char *fmt, ...) {
  char s[320];
  va_list a;
  va_start(a, fmt);
  int n = vsnprintf(s, sizeof s - 1, fmt, a);
  va_end(a);
  if (n > (int)sizeof s - 2) n = sizeof s - 2;
  s[n++] = '\n';
  limite(c, SO_SNDTIMEO, 3000);
  send(c, s, (size_t)n, 0);
}
__attribute__((format(printf, 1, 2))) static void montre(const char *fmt, ...) {
  char s[MOT];
  va_list a;
  va_start(a, fmt);
  vsnprintf(s, sizeof s, fmt, a);
  va_end(a);
  xQueueSend(mots, s, 0);
}

// ── What is measured ──────────────────────────────────────────────────────
struct Charge {
  int64_t quand;
  uint32_t libre[2];
};
static Charge charge() {
  return {us(), {(uint32_t)ulTaskGetIdleRunTimeCounterForCore(0), (uint32_t)ulTaskGetIdleRunTimeCounterForCore(1)}};
}
static int occupe(const Charge &a, const Charge &b, int coeur) {
  const int64_t dt = b.quand - a.quand, p = dt > 0 ? 100 - (int64_t)(b.libre[coeur] - a.libre[coeur]) * 100 / dt : 0;
  return (int)(p < 0 ? 0 : p > 100 ? 100 : p);
}
static bool joue() {
  static bluetooth::Etat b;                      // one task only comes here
  bluetooth::etat(&b);
  return b.joue;
}

// The first second is TCP finding its pace: it does not count.
static void recois(int c, uint32_t duree) {
  montre("Essai du débit : mesure %s le son Bluetooth…", joue() ? "avec" : "sans");
  limite(c, SO_RCVTIMEO, 500);
  const int64_t demande = us();
  int64_t premier = 0, debut = 0, dernier = 0, vu = 0;
  uint32_t octets = 0, silence = 0;
  size_t interne = SIZE_MAX;
  int vus = 0, sonores = 0;
  Charge avant = {};
  bluetooth::Trafic donne = {};
  for (;;) {
    const int n = recv(c, tampon, PLACE, 0);
    const int64_t t = us();
    if (!n || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) break;                   // Tower went away
    if (!permis) return repond(c, "non : un jeu est ouvert");
    if (!premier) {
      if (n > 0) premier = t;
      else if (t - demande > 5000000) break;
      continue;
    }
    if (!debut) {
      if (t - premier < 1000000) continue;
      debut = dernier = vu = t;
      avant = charge();
      donne = bluetooth::trafic();
      continue;
    }
    if (n > 0) octets += (uint32_t)n;
    if ((uint32_t)(t - dernier) > silence) silence = (uint32_t)(t - dernier);
    if (n > 0) dernier = t;
    if (t - vu > 50000) {
      vu = t;
      const size_t l = heap_caps_get_free_size(MALLOC_CAP_INTERNAL);
      if (l < interne) interne = l;
      vus++;
      sonores += joue();
    }
    if (t - debut < duree * 1000LL) continue;
    const Charge apres = charge();
    const bluetooth::Trafic x = bluetooth::trafic();
    const uint32_t ms = (uint32_t)((t - debut) / 1000), dixiemes = (uint32_t)(octets * 8ULL / (ms * 100ULL));
    repond(c, "ok octets=%u ms=%u silence=%u interne=%u coeurs=%d,%d son=%d usb=%u radio=%u", (unsigned)octets, (unsigned)ms,
           (unsigned)(silence / 1000), (unsigned)(vus ? interne / 1024 : 0), occupe(avant, apres, 0),
           occupe(avant, apres, 1), vus ? sonores * 100 / vus : 0, (unsigned)(x.usb - donne.usb), (unsigned)(x.radio - donne.radio));
    montre("Essai du débit : %u,%u Mbit/s %s le son Bluetooth", (unsigned)(dixiemes / 10), (unsigned)(dixiemes % 10),
           sonores * 2 > vus ? "avec" : "sans");
    return;
  }
  repond(c, "non : rien de recu");
}
static void envoie(int c, uint32_t duree) {
  montre("Essai du débit : mesure vers Tower…");
  limite(c, SO_SNDTIMEO, 500);
  for (const int64_t fin = us() + duree * 1000LL; permis && us() < fin;)
    if (send(c, tampon, PLACE, 0) < 0 && errno != EAGAIN && errno != EWOULDBLOCK) return;
}

// ── What is asked ─────────────────────────────────────────────────────────
static void etat(int c) {
  reseau::Etat w;
  reseau::etat(&w);
  bluetooth::Etat b;
  bluetooth::etat(&b);
  const reseau::Envois e = reseau::envois();
  int la = 0;
  for (int i = 0; i < b.nb_enceintes; i++) la |= b.enceintes[i].la;
  const char *v = strchr(esp_app_get_description()->version, '-');
  const bluetooth::Air a = bluetooth::choix();
  repond(c, "ok version=%s canal=%d dbm=%d reception=%d,%d,%d essai=%d cle=%04x:%04x prete=%d enceinte=%d joue=%d envois=%u jetes=%u attendu=%u garde=%d choix=%d,%d,%d,%d",
         v ? v + 1 : "?", w.canal, w.rssi, w.reception.fixes, w.reception.dynamiques, w.reception.fenetre, w.d_essai, b.vid,
         b.pid, b.cle == Cle::PRETE, la, b.joue, (unsigned)e.paquets, (unsigned)e.jetes, (unsigned)e.attendu_ms, e.gardes,
         a.bitpool, a.mbit, a.ecart, a.force);
}
static void lien(int c) {
  bluetooth::Lien l;
  if (!bluetooth::lien(&l)) return repond(c, "non : la cle ne repond pas");
  repond(c, "ok la=%d depart=%d maxi=%d puissance=%d qualite=%d rssi=%d canaux=%d", l.la, l.depart, l.maxi, l.puissance, l.qualite,
         l.rssi, l.canaux);
}
static void rappelle(int c) {
  if (!bluetooth::enceinte_la()) return repond(c, "non : pas d'enceinte");
  bluetooth::rappelle();
  bool partie = false;
  for (const int64_t fin = us() + 25000000; us() < fin; vTaskDelay(pdMS_TO_TICKS(100))) {
    const bool la = bluetooth::enceinte_la();
    partie |= !la;
    if (partie && la) return repond(c, "ok");
  }
  repond(c, "non : l'enceinte %s", partie ? "n'est pas revenue" : "n'a pas raccroche");
}
static void son(int c, bool oui) {
  if (oui && !bluetooth::enceinte_la()) return repond(c, "non : pas d'enceinte");
  bluetooth::regle_son(oui ? bluetooth::Son::TENU : bluetooth::Son::COUPE);
  for (const int64_t fin = us() + 12000000; us() < fin; vTaskDelay(pdMS_TO_TICKS(100)))
    if (joue() == oui) return repond(c, "ok");
  repond(c, "non : le son %s", oui ? "ne part pas" : "ne s'arrete pas");
}
static void repart(const reseau::Reception &r) {  // r.fenetre 0: as usual
  essai = r.fenetre ? SIGNE | (uint32_t)r.fenetre << 16 | (uint32_t)r.dynamiques << 8 | r.fixes : 0;
  contraire = ~essai;
  vTaskDelay(pdMS_TO_TICKS(500));                // the answer leaves
  a_redemarrer = true;
}
static void remet() {                            // all that needs no restart
  if (!touche) return;
  touche = false;
  ESP_LOGI(TAG, "everything as usual again");
  bluetooth::regle_son(bluetooth::Son::LIBRE);
  bluetooth::regle_muet(bluetooth::Muet::NON);
  bluetooth::regle_air(bluetooth::choix());
  reseau::garde(-1);
  if (faible) faible = !reseau::puissance(DBM);
  montre("Essai du débit terminé.");
}
static void normal() {
  remet();
  reseau::Etat w;
  reseau::etat(&w);
  if (!w.d_essai) return;
  montre("Essai du débit terminé : l’écran redémarre.");
  repart({});
}
static bool entre(int v, int a, int b) { return v >= a && v <= b; }
static void sert(int c) {
  char ligne[64], quoi[10] = "";
  if (!lit(c, ligne, sizeof ligne)) return;
  int x = -1, y = -1, z = -1, p = 0;
  const int n = sscanf(ligne, "%9s %d %d %d %d", quoi, &x, &y, &z, &p) - 1;
  const auto est = [&](const char *nom, int nombres) { return !strcmp(quoi, nom) && n == nombres; };
  if (est("etat", 0)) return etat(c);
  if (est("fin", 0)) {
    repond(c, "ok");
    return normal();
  }
  if (est("recois", 1) && entre(x, 1000, 60000)) return recois(c, (uint32_t)x);
  if (est("envoie", 1) && entre(x, 1000, 60000)) return envoie(c, (uint32_t)x);
  if (est("son", 1) && entre(x, 0, 1)) {
    touche = true;
    return son(c, x);
  }
  const bool air = (!x || entre(x, 10, 53)) && (!y || entre(y, 2, 3)) && entre(z, 0, 25) && entre(p, -40, 20);
  if ((est("air", 3) || est("air", 4)) && air) {
    touche = true;
    bluetooth::regle_air({(uint8_t)x, (uint8_t)y, (uint8_t)z, (int8_t)p});
    return repond(c, "ok");
  }
  if (est("choisi", 4) && air) {
    touche = a_garder = true;
    bluetooth::choisit({(uint8_t)x, (uint8_t)y, (uint8_t)z, (int8_t)p});
    return repond(c, "ok");
  }
  if (est("muet", 1) && entre(x, 0, 2)) {
    touche = true;
    bluetooth::regle_muet((bluetooth::Muet)x);
    return repond(c, "ok");
  }
  if (est("lien", 0)) return lien(c);
  if (est("rappelle", 0)) return rappelle(c);
  if (est("garde", 1) && entre(x, 0, 1)) {
    touche = true;
    reseau::garde(x);
    return repond(c, "ok");
  }
  if (est("dbm", 1) && entre(x, 2, DBM)) {
    touche = faible = true;
    return repond(c, reseau::puissance(x) ? "ok" : "non : le C6 refuse");
  }
  if (est("wifi", 3) && entre(x, 4, 40) && entre(y, 16, 96) && entre(z, 4, 64)) {
    ESP_LOGW(TAG, "restarting with %d + %d buffers in the C6 and a window of %d", x, y, z);
    montre("Essai du débit : l’écran redémarre avec un autre réglage.");
    repond(c, "ok");
    return repart({(uint8_t)x, (uint8_t)y, (uint8_t)z});
  }
  repond(c, "non : quoi ?");
}

// ── Listening ─────────────────────────────────────────────────────────────
static int ouvre() {
  const int p = socket(AF_INET, SOCK_STREAM, 0);
  if (p < 0) return p;
  const int oui = 1;
  setsockopt(p, SOL_SOCKET, SO_REUSEADDR, &oui, sizeof oui);
  limite(p, SO_RCVTIMEO, 300);                   // of accept()
  sockaddr_in a = {};
  a.sin_family = AF_INET;
  a.sin_port = htons(PORT);
  if (!bind(p, (const sockaddr *)&a, sizeof a) && !listen(p, 2)) return p;
  close(p);
  return -1;
}
static void ferme(int c) {                       // whole: Tower has what was sent to it
  shutdown(c, SHUT_WR);
  limite(c, SO_RCVTIMEO, 300);
  for (const int64_t fin = us() + 2000000; us() < fin;)
    if (recv(c, tampon, PLACE, 0) <= 0) break;
  close(c);
}
static void tache(void *) {
  int porte = -1;
  for (int64_t dernier = us();;) {
    if (!permis || a_redemarrer) {
      if (porte >= 0) close(porte);
      porte = -1;
      if (!a_redemarrer) remet();                // a game opens
      vTaskDelay(pdMS_TO_TICKS(300));
      dernier = us();
      continue;
    }
    if (porte < 0 && (porte = ouvre()) < 0) {
      vTaskDelay(pdMS_TO_TICKS(2000));
      continue;
    }
    const int c = accept(porte, nullptr, nullptr);
    if (c >= 0) {
      sert(c);
      ferme(c);
      dernier = us();
    } else if (us() - dernier > OUBLI * 1000LL) {
      normal();
    }
  }
}

void lance() {
  mots = xQueueCreate(4, MOT);
  tampon = (uint8_t *)heap_caps_calloc(1, PLACE, MALLOC_CAP_SPIRAM);
  if (tampon) xTaskCreate(tache, "banc", 6144, nullptr, 6, nullptr);
}
void permet(bool oui) { permis = oui; }
bool mot(char *vers, size_t place) {
  char s[MOT];
  if (!xQueueReceive(mots, s, 0)) return false;
  strlcpy(vers, s, place);
  return true;
}
bool redemarrage() { return a_redemarrer; }
bool choix() { return a_garder.exchange(false); }
}  // namespace banc
