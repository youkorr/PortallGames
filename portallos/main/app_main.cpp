// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// PortallOS: start, then one task for the glass, the pads and the pages.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "banc.h"
#include "bluetooth.h"
#include "carte.h"
#include "debit.h"
#include "ecran.h"
#include "essai.h"
#include "esp_app_desc.h"
#include "esp_attr.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "etat.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "jpeg.h"
#include "manettes.h"
#include "nvs_flash.h"
#include "reglages.h"
#include "reseau.h"
#include "retro.h"
#include "son.h"
#include "ui/pages.h"

static const char *TAG = "portallos";
static constexpr const char *PREFIXE = "PortallOS-";

static Reglages r;
static Modele m;
static Pages pages;
static Barre barre;
static Comparaison essai;

static uint32_t ms() { return (uint32_t)(esp_timer_get_time() / 1000); }
static bool passe(uint32_t quand) { return (int32_t)(ms() - quand) >= 0; }

// ── The other launcher ────────────────────────────────────────────────────
static bool autre_launcher() {
  if (m.provisoire) esp_ota_mark_app_invalid_rollback_and_reboot();        // comes back only if there is none
  const esp_partition_t *p = esp_ota_get_next_update_partition(nullptr);
  esp_app_desc_t d;
  if (!p || esp_ota_get_partition_description(p, &d) != ESP_OK || esp_ota_set_boot_partition(p) != ESP_OK) return false;
  ESP_LOGW(TAG, "going back to the other launcher, %s", d.version);
  carte_lumiere(0);
  esp_restart();
}
// Kept, but it crashes as soon as it starts: after three times in a row the other one takes over, and without one
// the next thing to do without is Bluetooth. Nobody would have the time to touch a button.
static RTC_NOINIT_ATTR uint32_t marque;            // the three below say something: no power cut since
static RTC_NOINIT_ATTR uint32_t chutes, sans_bluetooth, relance_cle;
static constexpr uint32_t MARQUE = 0x50a110cb;
static void surveille_chutes() {
  if (marque != MARQUE) chutes = sans_bluetooth = relance_cle = 0;
  marque = MARQUE;
  const esp_reset_reason_t q = esp_reset_reason();
  const bool chute = q == ESP_RST_PANIC || q == ESP_RST_INT_WDT || q == ESP_RST_TASK_WDT || q == ESP_RST_WDT;
  chutes = chute ? chutes + 1 : 0;
  if (chutes < 3) return;
  chutes = 0;
  ESP_LOGE(TAG, "three crashes in a row");
  if (!autre_launcher()) sans_bluetooth = 1;
}

// ── What the user reads ───────────────────────────────────────────────────
static uint32_t message_fin, ecrit_a;
static bool a_ecrire;
static bool frais;                   // m says what is
static bool auto_fait;               // PortallRetro was opened at the start, or somebody was faster
static void dit(const char *texte) {
  strlcpy(m.message, texte, sizeof m.message);
  message_fin = ms() + 6000;
}
static void reglage_change() {       // on the flash once the finger is done with the slider
  a_ecrire = true;
  ecrit_a = ms() + 2000;
}
static void range() {
  if (!a_ecrire) return;
  a_ecrire = false;
  reglages::ecrit(r);
}

static void regarde() {              // everything the pages show
  frais = true;
  reseau::Etat w;
  reseau::etat(&w);
  static bool numero;
  if (w.puce && !numero) {                       // the screen's own number, which Tower knows it by
    numero = true;
    char s[16];
    snprintf(s, sizeof s, "%02x%02x%02x%02x", w.mac[2], w.mac[3], w.mac[4], w.mac[5]);
    etat::cache(s);
    snprintf(s, sizeof s, "%02x:%02x:%02x:%02x", w.mac[2], w.mac[3], w.mac[4], w.mac[5]);
    etat::cache(s);
  }
  m.reseau = w.connecte ? Reseau::CONNECTE : w.lance && !w.connu ? Reseau::SANS_CARTE :
             w.puce || ms() < 20000 ? Reseau::RECHERCHE : Reseau::ABSENT;
  memcpy(m.ssid, w.ssid, sizeof m.ssid);
  memcpy(m.ip, w.ip_dite, sizeof m.ip);
  m.rssi = w.rssi;
  bluetooth::Etat b;
  bluetooth::etat(&b);
  m.cle = b.cle;
  memcpy(m.cle_dite, b.cle_dite, sizeof m.cle_dite);
  m.recherche = b.recherche;
  memcpy(m.enceintes, b.enceintes, sizeof m.enceintes);
  memcpy(m.manettes, b.manettes, sizeof m.manettes);
  m.nb_enceintes = b.nb_enceintes;
  m.nb_manettes = b.nb_manettes;
  m.luminosite = r.luminosite;
  m.volume = r.volume;
  m.auto_retro = r.auto_retro;
  m.mesures = r.mesures;
  m.deja_joue = r.deja_joue;
  const time_t t = time(nullptr);
  tm h;
  localtime_r(&t, &h);
  const bool heure = h.tm_year > 120;            // since 1900: the clock was set by the network
  m.heure = heure ? (int8_t)h.tm_hour : -1;
  m.minute = heure ? (int8_t)h.tm_min : -1;
  essai.dit(&m.essai);
  debit::etat(&m.debit);
  if (m.message[0] && passe(message_fin)) m.message[0] = 0;
}
static void dessine_pages(const Modele &avant) {
  pages.suit(avant, m);
  const Zone z = pages.change();
  if (z.vide()) return;
  Toile &t = ecran::toile();
  t.limite(z);
  pages.dessine(t, m);
  ecran::page(z);
}

// ── Over a game ───────────────────────────────────────────────────────────
static bool barre_change, levee_attendue;
static uint32_t ligne_fin;           // how long `ligne_dit` stays
static char ligne_dit[120];
static void dit_ligne(const char *texte) {
  strlcpy(ligne_dit, texte, sizeof ligne_dit);
  ligne_fin = ms() + 15000;
}
static void ouvre_barre() {
  barre.ouvre();
  barre_change = true;
  levee_attendue = true;
  manettes::garde(true);
  retro::doigts(nullptr, -1);
}
static void ferme_barre() {
  if (!barre.ouverte()) return;
  barre.ferme();
  ecran::bande_montre(ecran::BARRE, false);
  manettes::garde(false);
  retro::doigts(nullptr, -1);
}
static void virgule(char *s) {
  for (; *s; s++)
    if (*s == '.') *s = ',';
}
static void compte() {               // once a second
  static uint32_t o0, i0, t0;
  static uint32_t coupures;          // before this game
  static bool ligne;
  uint8_t c[2];
  etat::coeurs(c);
  const uint32_t o = retro::octets(), i = retro::images(), t = ms();
  const float dt = (float)(t - t0) * 1e-3f, mbits = (float)(o - o0) * 8e-6f / dt, images = (float)(i - i0) / dt;
  o0 = o;
  i0 = i;
  t0 = t;
  const bool jeu = retro::tourne(), courait = essai.court();
  bluetooth::Etat b;
  bluetooth::etat(&b);
  if (courait) {
    if (!jeu) essai.arrete();
    else if (!essai.passe({o, i, {c[0], c[1]}, b.joue}))
      dit_ligne(bluetooth::enceinte_la() ? "Essai arrêté : l’enceinte ne joue pas" : "Essai arrêté : pas d’enceinte connectée");
    else if (!essai.court()) {
      Essai e;
      essai.dit(&e);
      char s[120];
      snprintf(s, sizeof s, "Essai terminé : %.1f Mbit/s avec le son, %.1f sans", (double)e.avec.mbits, (double)e.sans.mbits);
      virgule(s);
      dit_ligne(s);
    }
    if (!essai.court()) barre_change = true;
  }
  son::coupe(essai.coupe());
  essai.dit(&m.essai);
  etat::note(m, mbits, images);
  const bluetooth::Attente a = bluetooth::attente();
  if (!jeu) {
    ligne = false;
    coupures = a.coupures;
    return;
  }
  const bool mot = ligne_dit[0] && !passe(ligne_fin);
  if (!mot) ligne_dit[0] = 0;
  const bool voulue = mot || r.mesures || essai.court();
  if (voulue) {
    char s[160], au_son[64] = "pas de son";
    const unsigned n = (unsigned)(a.coupures - coupures);
    if (b.joue) snprintf(au_son, sizeof au_son, "son : %u coupure%s, %u ms d’avance", n, n > 1 ? "s" : "", (unsigned)(a.voulu * 10 / 1764));
    snprintf(s, sizeof s, "%.0f images/s   ·   %.1f Mbit/s   ·   processeur %d %% et %d %%   ·   %s", (double)images,
             (double)mbits, c[0], c[1], au_son);
    virgule(s);
    dessine_ligne(ecran::bande(ecran::LIGNE), mot ? ligne_dit : s, m);
  }
  if (voulue || ligne) ecran::bande_montre(ecran::LIGNE, voulue);
  ligne = voulue;
}

// ── What the user asks ────────────────────────────────────────────────────
[[noreturn]] static void redemarre() {
  range();
  carte_lumiere(0);
  esp_restart();
}
static void joue() {
  debit::arrete(true);
  if (!r.deja_joue) {
    r.deja_joue = true;
    reglage_change();
  }
  if (!retro::lance()) return;
  reseau::discret(true);
  levee_attendue = true;
}
static void fais(const Demande &d) {
  if (d.action == Action::RIEN) return;
  frais = false;
  switch (d.action) {
    case Action::RIEN: return;
    case Action::JOUER: return joue();
    case Action::GARDER:
      esp_ota_mark_app_valid_cancel_rollback();
      m.provisoire = false;
      dit("PortallOS démarrera tout seul la prochaine fois.");
      return;
    case Action::ASSOCIER:
      if (m.cle == Cle::PRETE && !m.recherche) bluetooth::associe();
      return;
    case Action::CHOISIR_ENCEINTE: return bluetooth::enceinte(d.valeur);
    case Action::OUBLIER_ENCEINTE: return bluetooth::oublie_enceinte(d.valeur);
    case Action::OUBLIER_MANETTE: return bluetooth::oublie_manette(d.valeur);
    case Action::LUMINOSITE:
      r.luminosite = (uint8_t)d.valeur;
      carte_lumiere(r.luminosite);
      return reglage_change();
    case Action::VOLUME:
      r.volume = (uint8_t)d.valeur;
      son::volume(r.volume);
      return reglage_change();
    case Action::AUTO_RETRO:
      r.auto_retro = d.valeur;
      return reglage_change();
    case Action::MESURES:
      r.mesures = d.valeur;
      return reglage_change();
    case Action::REDEMARRER:
      sans_bluetooth = 0;
      redemarre();
    case Action::AUTRE_LAUNCHER:
      range();
      if (!autre_launcher()) dit("L’autre launcher n’est plus dans la mémoire de l’écran.");
      return;
    case Action::DEBIT:
      if (!d.valeur) return debit::arrete();
      if (m.reseau != Reseau::CONNECTE) return dit("Pas encore de Wi-Fi : l’écran cherche ton réseau.");
      if (m.recherche) return dit("La recherche Bluetooth coupe le Wi-Fi : attends qu’elle finisse.");
      return debit::commence(d.valeur == 2);
    case Action::REPRENDRE: return ferme_barre();
    case Action::ESSAI:
      if (d.valeur) essai.commence();
      else essai.arrete();
      return ferme_barre();
    case Action::QUITTER:
      ferme_barre();
      retro::quitte();
      return;
  }
}

static void doigts() {
  static int x, y;
  static bool pose;
  carte_doigt_t d[CARTE_DOIGTS];
  const int n = carte_doigts(d);
  if (n < 0) return;                             // the glass did not answer this time
  const bool jeu = retro::tourne();
  if (n) {
    x = d[0].x;
    y = d[0].y;
    auto_fait = true;
  }
  if (levee_attendue) {                          // what the fingers did before is over
    if (pose) pages.doigt(-1, -1, false, m);
    pose = false;
    if (n) return;
    levee_attendue = false;
  }
  if (jeu && !barre.ouverte()) {
    pose = false;
    if (n >= 4) return ouvre_barre();
    retro::Doigt v[CARTE_DOIGTS];
    for (int i = 0; i < n; i++) v[i] = {d[i].x, d[i].y, d[i].id};
    return retro::doigts(v, n);
  }
  if (!n && !pose) return;
  barre_change |= n && !pose;
  pose = n > 0;
  if (jeu) {
    fais(barre.doigt(x, y - (HAUTEUR - BARRE_H), pose, m));
  } else {
    fais(pages.doigt(x, y, pose, m));
  }
}
static void touches() {
  const bool jeu = retro::tourne(), maison = manettes::maison();
  Touche k;
  const bool la = manettes::touche(&k);
  if (jeu) {
    if (maison) {
      if (barre.ouverte()) ferme_barre();
      else ouvre_barre();
    } else if (la && barre.ouverte()) {
      fais(barre.touche(k, m));
      barre_change = true;
    }
    return;
  }
  if (maison) k = Touche::RETOUR;
  if (!maison && !la) return;
  auto_fait = true;
  fais(pages.touche(k, m));
}

// Bluetooth belongs to the dongle it was started on: another one in its place needs a restart, and nobody should have
// to know that. Once, until a dongle works: if it does not help, the page says so and the button is there.
static void suit_la_cle(bool jeu) {
  static uint32_t depuis;                        // it needs one since then, 0 if not
  static bool dit_au_jeu, annonce;
  if (m.cle == Cle::PRETE) relance_cle = 0;
  if (m.cle != Cle::AUTRE && m.cle != Cle::BLOQUEE) {
    depuis = 0;
    dit_au_jeu = annonce = false;
    return;
  }
  if (relance_cle || m.provisoire) return;       // an app that is not kept yet would not come back
  if (jeu) {
    if (!dit_au_jeu)
      dit_ligne(m.cle == Cle::AUTRE ? "Nouvelle clé Bluetooth : elle servira quand tu quitteras le jeu" :
                "Bluetooth arrêté : l’écran redémarrera quand tu quitteras le jeu");
    dit_au_jeu = true;
    depuis = 0;
    annonce = false;
    return;
  }
  if (!depuis) depuis = ms() | 1;
  const int32_t t = (int32_t)(ms() - depuis);
  if (t > 1000 && !annonce) {
    annonce = true;
    frais = false;
    dit(m.cle == Cle::AUTRE ? "Nouvelle clé Bluetooth : l’écran redémarre pour s’en servir…" :
        "Le Bluetooth s’est arrêté en démarrant : l’écran redémarre…");
  }
  if (t < 5000) return;
  relance_cle = 1;
  redemarre();
}

static void tache(void *) {
  bool jouait = false, serveur = false;
  uint32_t vu = 0, compte_a = 0;
  for (;; vTaskDelay(pdMS_TO_TICKS(10))) {
    const Modele avant = m;
    doigts();
    touches();
    const bool jeu = retro::tourne();
    if (jouait && !jeu) {                        // the glass is ours again
      ferme_barre();
      essai.arrete();
      son::coupe(false);
      reseau::discret(false);
      levee_attendue = true;
      pages.tout();
      if (retro::mot()[0]) dit(retro::mot());
    }
    jouait = jeu;
    if (passe(compte_a)) {
      compte_a = ms() + 1000;
      compte();
    }
    if (debit::court() && !pages.sur_debit()) debit::arrete();
    if (!frais || passe(vu)) {
      vu = ms() + 250;
      regarde();
    }
    if (a_ecrire && passe(ecrit_a)) range();
    // The measuring bench: somebody at the screen turned the measures on, and nothing else is going on.
    banc::permet(r.mesures && !jeu && !m.provisoire && m.reseau == Reseau::CONNECTE && !debit::court());
    if (banc::mot(m.message, sizeof m.message)) message_fin = ms() + 12000;
    if (banc::choix()) {
      r.air = bluetooth::choix();
      reglage_change();
    }
    if (banc::redemarrage()) redemarre();
    if (ms() > 60000) chutes = 0;
    suit_la_cle(jeu);
    if (!serveur && m.reseau == Reseau::CONNECTE) {
      serveur = true;
      etat::lance();
    }
    if (jeu) {
      if (barre.ouverte() && barre_change) {
        barre.dessine(ecran::bande(ecran::BARRE), m);
        ecran::bande_montre(ecran::BARRE, true);
        barre_change = false;
      }
      ecran::bandes_a_jour();
      continue;
    }
    dessine_pages(avant);
    if (!auto_fait && m.reseau == Reseau::CONNECTE) {
      auto_fait = true;
      joue();
    }
  }
}

// ── Start ─────────────────────────────────────────────────────────────────
static const uint32_t *heros() {
  extern const uint8_t debut[] asm("_binary_heros_jpg_start"), fin[] asm("_binary_heros_jpg_end");
  uint32_t *px = (uint32_t *)heap_caps_malloc(HEROS_W * HEROS_H * 4, MALLOC_CAP_SPIRAM);
  if (px && jpeg::decode_rgb(debut, (size_t)(fin - debut), px, HEROS_W, HEROS_H)) return px;
  heap_caps_free(px);
  return nullptr;
}

extern "C" void app_main(void) {
  etat::journal();
  // Never erased, whatever it says: Gil's launcher keeps its settings and the Bluetooth pairings there.
  esp_err_t err = nvs_flash_init();
  if (err != ESP_OK) ESP_LOGE(TAG, "settings memory: %s", esp_err_to_name(err));
  const esp_app_desc_t *moi = esp_app_get_description();
  const bool prefixe = !strncmp(moi->version, PREFIXE, strlen(PREFIXE));
  strlcpy(m.version, moi->version + (prefixe ? strlen(PREFIXE) : 0), sizeof m.version);
  esp_ota_img_states_t s;
  m.provisoire = esp_ota_get_state_partition(esp_ota_get_running_partition(), &s) == ESP_OK && s == ESP_OTA_IMG_PENDING_VERIFY;
  ESP_LOGI(TAG, "%s, PortallRetro %s%s", moi->version, retro::version(), m.provisoire ? ", not kept yet" : "");
  surveille_chutes();

  reglages::lit(&r);
  setenv("TZ", "CET-1CEST,M3.5.0,M10.5.0/3", 1);
  tzset();
  if ((err = ecran::ouvre()) != ESP_OK) {
    ESP_LOGE(TAG, "no screen: %s", esp_err_to_name(err));
    vTaskDelay(pdMS_TO_TICKS(500));
    abort();                                     // back to the launcher before
  }
  pages.heros(heros());
  regarde();
  dessine_pages(m);
  carte_attend(100);
  carte_lumiere(r.luminosite);
  son::volume(r.volume);
  auto_fait = !r.auto_retro || m.provisoire;
  if (carte_toucher() != ESP_OK) ESP_LOGE(TAG, "the glass does not answer");
  retro::prepare();
  bluetooth::choisit(r.air);
  bluetooth::lance(sans_bluetooth);

  reglages::lit_reseau(&r);
  etat::cache(r.ssid);
  etat::cache(r.secret);
  const reseau::Reception essaye = banc::reception();
  if (essaye.fenetre) auto_fait = true;          // the bench goes on from Tower: no game in its way
  reseau::lance(r.ssid, r.secret, essaye);
  memset(r.secret, 0, sizeof r.secret);
  banc::lance();
  if (sans_bluetooth) dit("L’écran s’est arrêté trois fois de suite : il a démarré sans Bluetooth.");
  xTaskCreate(tache, "pages", 10240, nullptr, 4, nullptr);
}
