// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "etat.h"

#include <initializer_list>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "bluetooth.h"
#include "carte.h"
#include "esp_app_desc.h"
#include "esp_core_dump.h"
#include "esp_heap_caps.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "reseau.h"
#include "retro.h"

namespace etat {
// ── The journal: the last lines, in a ring ────────────────────────────────
static constexpr size_t GARDE = 24 * 1024;
static char *anneau;
static size_t ecrit;                             // characters since the start
static portMUX_TYPE tour = portMUX_INITIALIZER_UNLOCKED;
static vprintf_like_t avant;
static char secrets[4][66];

static int garde(const char *fmt, va_list a) {
  va_list b;
  va_copy(b, a);
  char s[200];
  int n = vsnprintf(s, sizeof s, fmt, b);
  va_end(b);
  if (n >= (int)sizeof s) {
    n = sizeof s - 1;
    s[n - 1] = '\n';
  }
  portENTER_CRITICAL(&tour);
  for (int i = 0; i < n; i++) anneau[ecrit++ % GARDE] = s[i];
  portEXIT_CRITICAL(&tour);
  return avant ? avant(fmt, a) : n;
}
void journal() {
  anneau = (char *)heap_caps_calloc(1, GARDE, MALLOC_CAP_SPIRAM);
  if (anneau) avant = esp_log_set_vprintf(garde);
}
void cache(const char *secret) {
  if (strlen(secret) < 3) return;
  for (auto &s : secrets)
    if (!s[0]) {
      strlcpy(s, secret, sizeof s);
      return;
    }
}
static void raye(char *t) {
  for (const auto &s : secrets)
    if (s[0])
      for (char *p = t; (p = strcasestr(p, s)) != nullptr;) p = (char *)memset(p, '*', strlen(s)) + strlen(s);
}

// ── Load ──────────────────────────────────────────────────────────────────
void coeurs(uint8_t pct[2]) {
  static uint32_t libre[2];
  static int64_t depuis;
  const int64_t ici = esp_timer_get_time(), dt = ici - depuis;
  for (int i = 0; i < 2; i++) {
    const uint32_t l = (uint32_t)ulTaskGetIdleRunTimeCounterForCore(i);
    const int64_t p = dt > 0 ? 100 - (int64_t)(l - libre[i]) * 100 / dt : 0;
    pct[i] = (uint8_t)(p < 0 ? 0 : p > 100 ? 100 : p);
    libre[i] = l;
  }
  depuis = ici;
}

// ── The page ──────────────────────────────────────────────────────────────
static SemaphoreHandle_t verrou;
static Modele dernier;
static float mbits_, images_;
void note(const Modele &m, float mbits, float images) {
  if (!verrou) return;
  xSemaphoreTake(verrou, portMAX_DELAY);
  dernier = m;
  mbits_ = mbits;
  images_ = images;
  xSemaphoreGive(verrou);
}

static const char *raison() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "mise sous tension";
    case ESP_RST_SW: return "redemarrage voulu";
    case ESP_RST_PANIC: return "plantage";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "chien de garde";
    case ESP_RST_BROWNOUT: return "alimentation trop faible";
    default: return "autre";
  }
}
static void plantage(httpd_req_t *r) {
  // The report stays in the flash from one firmware to the next: only one of this very image can be read.
  esp_core_dump_summary_t *d = (esp_core_dump_summary_t *)heap_caps_calloc(1, sizeof *d, MALLOC_CAP_SPIRAM);
  if (d && esp_core_dump_get_summary(d) == ESP_OK) {
    char moi[sizeof d->app_elf_sha256] = "", s[160];
    esp_app_get_elf_sha256(moi, sizeof moi);
    const bool le_mien = !strncmp(moi, (const char *)d->app_elf_sha256, strlen(moi) < 9 ? strlen(moi) : 9);
    snprintf(s, sizeof s, "dernier plantage : tache %s, pc 0x%08x, ra 0x%08x, cause %u, adresse 0x%08x (%s)\n", d->exc_task,
             (unsigned)d->exc_pc, (unsigned)d->ex_info.ra, (unsigned)d->ex_info.mcause, (unsigned)d->ex_info.mtval,
             le_mien ? "cette version" : "une autre version");
    httpd_resp_sendstr_chunk(r, s);
    char pourquoi[160];
    if (le_mien && esp_core_dump_get_panic_reason(pourquoi, sizeof pourquoi) == ESP_OK) {
      snprintf(s, sizeof s, "  %.150s\n", pourquoi);
      httpd_resp_sendstr_chunk(r, s);
    }
  } else {
    httpd_resp_sendstr_chunk(r, "dernier plantage : aucun\n");
  }
  heap_caps_free(d);
}

static esp_err_t page_etat(httpd_req_t *r) {
  Modele *m = (Modele *)heap_caps_malloc(sizeof(Modele), MALLOC_CAP_SPIRAM);
  if (!m) return httpd_resp_send_500(r);
  xSemaphoreTake(verrou, portMAX_DELAY);
  *m = dernier;
  const float mb = mbits_, im = images_;
  xSemaphoreGive(verrou);
  reseau::Etat w;
  reseau::etat(&w);
  bluetooth::Etat b;
  bluetooth::etat(&b);
  uint8_t c[2];
  // Its own second: the screen's figures keep theirs.
  const uint32_t l0 = (uint32_t)ulTaskGetIdleRunTimeCounterForCore(0), l1 = (uint32_t)ulTaskGetIdleRunTimeCounterForCore(1);
  vTaskDelay(pdMS_TO_TICKS(1000));
  c[0] = (uint8_t)(100 - ((uint32_t)ulTaskGetIdleRunTimeCounterForCore(0) - l0) / 10000);
  c[1] = (uint8_t)(100 - ((uint32_t)ulTaskGetIdleRunTimeCounterForCore(1) - l1) / 10000);

  httpd_resp_set_type(r, "text/plain; charset=utf-8");
  char s[256];
  const auto dit = [&](const char *fmt, auto... x) {
    snprintf(s, sizeof s, fmt, x...);
    httpd_resp_sendstr_chunk(r, s);
  };
  const int64_t t = esp_timer_get_time() / 1000000;
  dit("PortallOS %s%s, PortallRetro %s\n", m->version, m->provisoire ? " (pas encore garde)" : "", retro::version());
  dit("allume depuis %d min %02d s, dernier demarrage : %s\n", (int)(t / 60), (int)(t % 60), raison());
  dit("processeur : %d %% et %d %%\n", c[0], c[1]);
  dit("memoire interne libre : %u Kio (au plus bas %u, plus grand bloc %u) ; PSRAM : %u Kio\n",
      (unsigned)(heap_caps_get_free_size(MALLOC_CAP_INTERNAL) / 1024),
      (unsigned)(heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL) / 1024),
      (unsigned)(heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL) / 1024),
      (unsigned)(heap_caps_get_free_size(MALLOC_CAP_SPIRAM) / 1024));
  dit("Wi-Fi : puce %s, %s, canal %d, %d dBm, %u coupure(s), derniere raison %d\n", w.puce ? "presente" : "muette",
      w.connecte ? "connecte" : "pas connecte", w.canal, w.rssi, (unsigned)w.coupures, w.raison);
  const reseau::Envois e = reseau::envois();
  if (w.puce) dit("  reception : %d + %d tampons, fenetre %d%s ; envois : %u, dont %u jete(s), %u ms d'attente\n", w.reception.fixes,
                  w.reception.dynamiques, w.reception.fenetre, w.d_essai ? " (a l'essai)" : "", (unsigned)e.paquets, (unsigned)e.jetes,
                  (unsigned)e.attendu_ms);
  static const char *const cles[] = {"absente", "en demarrage", "prete", "autre que celle du demarrage", "bloquee au demarrage",
                                     "muette", "sans programme de cle", "coupee apres trois plantages"};
  dit("Bluetooth : cle %s, son %s\n", cles[(int)b.cle], b.joue ? "envoye" : "arrete");
  const bluetooth::Air x = bluetooth::choix();
  const bluetooth::Attente a = bluetooth::attente();
  dit("  avance du son : %u ms sur %u, %u coupure(s) depuis l'allumage\n", (unsigned)(a.la * 10 / 1764), (unsigned)(a.voulu * 10 / 1764),
      (unsigned)a.coupures);
  if (!(x == bluetooth::Air{})) dit("  reglage garde : bitpool %d, %d Mbit/s, %d MHz d'ecart, %d dBm\n", x.bitpool, x.mbit, x.ecart, x.force);
  if (b.vid) dit("  cle %04x:%04x%s%s%s\n", b.vid, b.pid, b.cle_dite[0] ? ", " : "", b.cle_dite, b.le ? ", avec LE" : b.cle == Cle::PRETE ? ", sans LE" : "");
  if (b.serie) dit("  sa ligne : %u trou(s) rattrape(s), %u trame(s) abimee(s), %u debordement(s)\n", (unsigned)b.trous, (unsigned)b.abimees, (unsigned)b.debords);
  for (int i = 0; i < b.nb_enceintes; i++) dit("  enceinte %d : %s%s\n", i + 1, b.enceintes[i].la ? "connectee" : "absente", b.enceintes[i].choisi ? ", choisie" : "");
  for (int i = 0; i < b.nb_manettes; i++) dit("  manette %d : %s, batterie %d\n", i + 1, b.manettes[i].la ? "connectee" : "absente", b.manettes[i].batterie);
  dit("jeu : %s, %.1f Mbit/s, %.1f images/s, ecran en %s\n", retro::tourne() ? "ouvert" : "ferme", (double)mb, (double)im, carte_yuv() ? "YUV 4:2:2" : "RGB565");
  if (m->essai.etape) dit("essai du son : en cours, etape %d sur %d\n", m->essai.etape, m->essai.etapes);
  else if (m->essai.fait) {
    const Mesure &a = m->essai.avec, &z = m->essai.sans;
    dit("essai du son : avec %.1f Mbit/s, %.1f images/s, coeurs %d et %d %%\n", (double)a.mbits, (double)a.images, a.coeur[0], a.coeur[1]);
    dit("               sans %.1f Mbit/s, %.1f images/s, coeurs %d et %d %%\n", (double)z.mbits, (double)z.images, z.coeur[0], z.coeur[1]);
  }
  for (const Vitesse *v : {&m->debit.sans, &m->debit.avec, &m->debit.net})
    if (v->recoit > 0)
      dit("test de debit : %s %.1f Mbit/s recus, %.1f envoyes, delai %.1f ms (au pire %.0f)\n",
          v == &m->debit.sans ? "sans le son" : v == &m->debit.avec ? "avec le son" : m->debit.serveur, (double)v->recoit, (double)v->envoie,
          (double)v->delai, (double)v->pire);
  plantage(r);
  heap_caps_free(m);
  return httpd_resp_sendstr_chunk(r, nullptr);
}

static esp_err_t page_journal(httpd_req_t *r) {
  char *t = anneau ? (char *)heap_caps_malloc(GARDE + 1, MALLOC_CAP_SPIRAM) : nullptr;
  if (!t) return httpd_resp_send_500(r);
  portENTER_CRITICAL(&tour);
  const size_t fin = ecrit;
  portEXIT_CRITICAL(&tour);
  // The oldest lines may be written over meanwhile: at worst they are odd.
  const size_t n = fin < GARDE ? fin : GARDE;
  for (size_t i = 0; i < n; i++) {
    const char c = anneau[(fin - n + i) % GARDE];
    t[i] = c ? c : ' ';
  }
  t[n] = 0;
  raye(t);
  httpd_resp_set_type(r, "text/plain; charset=utf-8");
  const esp_err_t err = httpd_resp_send(r, t, (ssize_t)n);
  heap_caps_free(t);
  return err;
}

void lance() {
  verrou = xSemaphoreCreateMutex();
  httpd_config_t c = HTTPD_DEFAULT_CONFIG();
  c.max_open_sockets = 2;
  c.lru_purge_enable = true;
  c.stack_size = 6144;
  c.task_priority = 3;                           // after everything that matters
  httpd_handle_t h;
  if (httpd_start(&h, &c) != ESP_OK) return;
  const httpd_uri_t pages[] = {{.uri = "/etat", .method = HTTP_GET, .handler = page_etat, .user_ctx = nullptr},
                               {.uri = "/journal", .method = HTTP_GET, .handler = page_journal, .user_ctx = nullptr}};
  for (const httpd_uri_t &p : pages) httpd_register_uri_handler(h, &p);
}
}  // namespace etat
