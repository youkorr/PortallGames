// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "debit.h"

#include <algorithm>
#include <atomic>
#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "bluetooth.h"
#include "compteur.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "reseau.h"

namespace debit {
static const char *TAG = "debit";
static constexpr uint16_t APPEL = 15062, PORTE = 5011, DERNIERE = 5019;    // Tower listens there, and comes here
static constexpr uint32_t PATIENCE = 20000, SILENCE = 5000;                // ms: until Tower comes; without a byte from it
static constexpr uint32_t RECEPTION = 6000, ENVOI = 5000;                  // ms, a first second that does not count included
static constexpr int QUESTIONS = 25, ECART = 40;                           // one every 40 ms
static constexpr uint32_t COLONNE = RECEPTION + ENVOI + QUESTIONS * (ECART + 5) + 700, MISE_EN_SON = 2000;     // ms, about
static constexpr size_t PLACE = 16 * 1024;

static portMUX_TYPE verrou = portMUX_INITIALIZER_UNLOCKED;
static Debit le_debit;                           // under the lock
static std::atomic<bool> tourne{false}, stop{false};
static int64_t parti;                            // the first question; 0 before
static uint32_t prevu;                           // ms from there to the end
static uint8_t *tampon;                          // a block to send behind its length; what is received

static int64_t us() { return esp_timer_get_time(); }
template <class F> static void change(F f) {
  portENTER_CRITICAL(&verrou);
  f(le_debit);
  portEXIT_CRITICAL(&verrou);
}
static void montre(float direct) {
  const int64_t fait = parti ? (us() - parti) / 10 / prevu : 0;
  change([&](Debit &d) {
    d.direct = direct;
    d.avance = (uint8_t)(fait > 99 ? 99 : fait);
  });
}
static void phase(Debit::Phase p, bool son) {
  change([&](Debit &d) {
    d.phase = p;
    d.son = son;
    d.direct = 0;
  });
  montre(0);
}

// ── The line to Tower ─────────────────────────────────────────────────────
static void limite(int c, int quoi, uint32_t ms) {
  const timeval t = {(time_t)(ms / 1000), (suseconds_t)(ms % 1000 * 1000)};
  setsockopt(c, SOL_SOCKET, quoi, &t, sizeof t);
}
static int porte(uint16_t *port) {
  const int p = socket(AF_INET, SOCK_STREAM, 0);
  if (p < 0) return -1;
  const int oui = 1;
  setsockopt(p, SOL_SOCKET, SO_REUSEADDR, &oui, sizeof oui);
  limite(p, SO_RCVTIMEO, 300);                   // of accept(): the time between two calls
  sockaddr_in a = {};
  a.sin_family = AF_INET;
  for (*port = PORTE; *port <= DERNIERE; ++*port) {
    a.sin_port = htons(*port);
    if (!bind(p, (const sockaddr *)&a, sizeof a) && !listen(p, 1)) return p;
  }
  close(p);
  return -1;
}
static int attend_tower() {
  reseau::Etat w;
  reseau::etat(&w);
  uint16_t port;
  const int p = porte(&port), u = socket(AF_INET, SOCK_DGRAM, 0), oui = 1;
  int c = -1;
  if (p >= 0 && u >= 0) {
    setsockopt(u, SOL_SOCKET, SO_BROADCAST, &oui, sizeof oui);
    char mot[40];
    const int n = snprintf(mot, sizeof mot, "PG1 PAD %02X%02X%02X%02X %u", w.mac[2], w.mac[3], w.mac[4], w.mac[5], port);
    sockaddr_in a = {};
    a.sin_family = AF_INET;
    a.sin_port = htons(APPEL);
    a.sin_addr.s_addr = htonl(INADDR_BROADCAST);
    for (const int64_t fin = us() + PATIENCE * 1000LL; c < 0 && !stop && us() < fin;) {
      sendto(u, mot, (size_t)n, 0, (const sockaddr *)&a, sizeof a);
      c = accept(p, nullptr, nullptr);
      if (c < 0 && errno != EAGAIN && errno != EWOULDBLOCK) vTaskDelay(pdMS_TO_TICKS(300));
    }
  }
  if (u >= 0) close(u);
  if (p >= 0) close(p);
  if (c < 0) return c;
  setsockopt(c, IPPROTO_TCP, TCP_NODELAY, &oui, sizeof oui);
  limite(c, SO_RCVTIMEO, 200);                   // how long it takes to notice "stop"
  limite(c, SO_SNDTIMEO, 200);
  return c;
}
// recv() or send() brought nothing: is it worth another try?
static bool raccroche;                           // Tower closed the line
static bool insiste(int n, int64_t depuis) {
  raccroche = !n || errno == ECONNRESET;
  return n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK) && !stop && us() - depuis < SILENCE * 1000LL;
}
static bool lit(int c, void *vers, size_t reste) {
  int64_t depuis = us();
  for (uint8_t *p = (uint8_t *)vers; reste;) {
    const int n = recv(c, p, reste, 0);
    if (n > 0) {
      p += n;
      reste -= (size_t)n;
      depuis = us();
    } else if (!insiste(n, depuis)) {
      return false;
    }
  }
  return true;
}
static bool ecrit(int c, const void *quoi, size_t reste, Compteur *compte = nullptr) {
  int64_t depuis = us();
  for (const uint8_t *p = (const uint8_t *)quoi; reste;) {
    const int n = send(c, p, reste, 0);
    if (n > 0) {
      p += n;
      reste -= (size_t)n;
      depuis = us();
      if (compte) compte->passe(depuis, (uint32_t)n);
    } else if (!insiste(n, depuis)) {
      return false;
    }
  }
  return true;
}
// Both ways: a letter and a number, eight bytes.
struct Mot {
  char lettre, rien[3];
  uint32_t valeur;
};
static_assert(sizeof(Mot) == 8);
static bool demande(int c, char lettre, uint32_t valeur) {
  const Mot m = {lettre, {}, valeur};
  return ecrit(c, &m, sizeof m);
}
static bool reponse(int c, char lettre, uint32_t *valeur) {
  Mot m;
  if (!lit(c, &m, sizeof m) || m.lettre != lettre) return false;
  *valeur = m.valeur;
  return true;
}

// ── The three measures ────────────────────────────────────────────────────
static bool delai(int c, Vitesse *v) {
  float t[QUESTIONS];
  for (int i = 0; i < QUESTIONS; i++) {
    if (stop) return false;
    const int64_t avant = us();
    uint32_t n;
    if (!demande(c, 'E', (uint32_t)i) || !reponse(c, 'E', &n) || n != (uint32_t)i) return false;
    t[i] = (float)(us() - avant) * 1e-3f;
    montre(0);
    vTaskDelay(pdMS_TO_TICKS(ECART));
  }
  std::sort(t, t + QUESTIONS);
  v->delai = t[QUESTIONS / 2];
  v->pire = t[QUESTIONS - 1];
  return true;
}
static bool recoit(int c, Vitesse *v) {          // the screen counts
  if (!demande(c, 'D', RECEPTION)) return false;
  Compteur k;
  int64_t vu = 0;
  for (uint32_t bloc;;) {
    if (!lit(c, &bloc, sizeof bloc) || bloc > 1 << 20) return false;
    if (!bloc) break;
    for (int64_t depuis = us(); bloc;) {
      if (stop) return false;                    // bytes that keep coming never let insiste() say so
      const int n = recv(c, tampon, std::min<size_t>(bloc, PLACE), 0);
      const int64_t t = us();
      if (n > 0) {
        bloc -= (uint32_t)n;
        k.passe(depuis = t, (uint32_t)n);
      } else if (!insiste(n, depuis)) {
        return false;
      }
      if (t - vu > 50000) {
        vu = t;
        montre(k.direct(t));
      }
    }
  }
  v->recoit = k.total();
  return v->recoit > 0;
}
static bool envoie(int c, Vitesse *v) {          // Tower counts: here, only what leaves for the C6 is known
  if (!demande(c, 'U', 0)) return false;
  const uint32_t taille = PLACE, rien = 0;
  memcpy(tampon, &taille, sizeof taille);
  Compteur k;
  for (const int64_t fin = us() + ENVOI * 1000LL; us() < fin;) {
    if (stop || !ecrit(c, tampon, sizeof taille + PLACE, &k)) return false;
    montre(k.direct(us()));
  }
  uint32_t bits;
  if (!ecrit(c, &rien, sizeof rien) || !reponse(c, 'U', &bits)) return false;
  v->envoie = (float)bits * 1e-6f;
  return bits > 0;
}

// ── From one end to the other ─────────────────────────────────────────────
static bool joue() {
  static bluetooth::Etat b;                      // one task only comes here
  bluetooth::etat(&b);
  return b.joue;
}
// The sound runs on silence, or not at all. False: it does not do as it is told.
static bool regle(bool son) {
  bluetooth::regle_son(son ? bluetooth::Son::TENU : bluetooth::Son::COUPE);
  for (const int64_t fin = us() + 12000000; joue() != son; vTaskDelay(pdMS_TO_TICKS(100))) {
    if (stop || us() > fin) return false;
    montre(0);
  }
  for (int i = 0; i < 10 && !stop; i++) vTaskDelay(pdMS_TO_TICKS(son ? 100 : 30));        // and has settled
  return !stop;
}
static bool colonne(int c, bool son) {
  Vitesse v = {};
  phase(Debit::DELAI, son);
  bool bon = delai(c, &v);
  if (bon) {
    change([&](Debit &d) { (son ? d.avec : d.sans) = v; });
    phase(Debit::RECOIT, son);
    bon = recoit(c, &v);
  }
  if (bon) {
    change([&](Debit &d) { (son ? d.avec : d.sans) = v; });
    phase(Debit::ENVOIE, son);
    bon = envoie(c, &v);
  }
  // A speaker that went away meanwhile: this is not what it costs.
  if (son && !joue()) v = {};
  change([&](Debit &d) { (son ? d.avec : d.sans) = v; });
  return bon;
}
static void raconte(int c) {                     // for Tower's log and for ours
  struct Colonne {
    uint32_t recoit, envoie;                     // kbit/s
    uint16_t delai, pire;                        // tenths of a ms
  };
  struct {
    Colonne sans, avec;
    int8_t dbm;
    uint8_t canal, rien[2];
  } r = {};
  static_assert(sizeof r == 28);
  Debit d;
  etat(&d);
  const auto dixiemes = [](float ms) { return (uint16_t)std::min(65535L, lroundf(ms * 10)); };
  const auto range = [&](const Vitesse &v) {
    return Colonne{(uint32_t)lroundf(v.recoit * 1000), (uint32_t)lroundf(v.envoie * 1000), dixiemes(v.delai), dixiemes(v.pire)};
  };
  reseau::Etat w;
  reseau::etat(&w);
  r.sans = range(d.sans);
  r.avec = range(d.avec);
  r.dbm = w.rssi;
  r.canal = w.canal;
  if (demande(c, 'R', sizeof r)) ecrit(c, &r, sizeof r);
  for (const Vitesse *v : {&d.sans, &d.avec})
    if (v->recoit > 0)
      ESP_LOGI(TAG, "%s the sound: %.1f Mbit/s in, %.1f out, %.1f ms (%.0f at worst)", v == &d.sans ? "without" : "with", (double)v->recoit,
               (double)v->envoie, (double)v->delai, (double)v->pire);
}
static void ferme(int c) {                       // Tower has read everything
  shutdown(c, SHUT_WR);
  for (const int64_t fin = us() + 1000000; us() < fin && !stop;) {
    const int n = recv(c, tampon, PLACE, 0);
    if (!n || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) break;
  }
  close(c);
}
static Debit::Phase mesure() {
  const auto rate = [](Debit::Phase p) { return stop ? Debit::REPOS : p; };
  const int c = attend_tower();
  if (c < 0) return rate(Debit::PERSONNE);
  uint32_t version;
  raccroche = false;
  if (!ecrit(c, "PGT\1\0\0\0", 7) || !reponse(c, 'G', &version)) {
    close(c);
    return rate(raccroche ? Debit::ANCIEN : Debit::COUPE);                 // an older server hangs up on such a word
  }
  prevu = bluetooth::enceinte_la() ? 2 * COLONNE + MISE_EN_SON : COLONNE;
  parti = us();
  bool bon = regle(false) && colonne(c, false);
  if (bon && bluetooth::enceinte_la()) {
    phase(Debit::ENCEINTE, true);
    if (regle(true)) bon = colonne(c, true);
    else bon = !stop;                            // it does not start: what is known without it is worth something
  }
  if (bon) raconte(c);
  ferme(c);
  return bon ? Debit::FINI : rate(Debit::COUPE);
}
static void tache(void *) {
  tampon = (uint8_t *)heap_caps_calloc(1, sizeof(uint32_t) + PLACE, MALLOC_CAP_SPIRAM);
  parti = 0;
  reseau::discret(true);
  const Debit::Phase fin = tampon ? mesure() : Debit::COUPE;
  bluetooth::regle_son(bluetooth::Son::LIBRE);
  reseau::discret(false);
  heap_caps_free(tampon);
  change([&](Debit &d) {
    d.phase = fin;
    d.direct = 0;
    if (fin == Debit::REPOS && d.sans.envoie <= 0) d.sans = {};            // half of a column says nothing
    tourne = false;
  });
  vTaskDelete(nullptr);
}

void commence() {
  if (tourne.exchange(true)) return;
  stop = false;
  change([](Debit &d) {
    d = {};
    d.phase = Debit::CHERCHE;
  });
  if (xTaskCreate(tache, "debit", 6144, nullptr, 6, nullptr) == pdPASS) return;
  change([](Debit &d) { d.phase = Debit::COUPE; });
  tourne = false;
}
void arrete(bool attend) {
  if (!tourne) return;
  stop = true;
  while (attend && tourne) vTaskDelay(pdMS_TO_TICKS(20));
}
bool court() { return tourne; }
void etat(Debit *o) {
  change([&](Debit &d) { *o = d; });
}
}  // namespace debit
