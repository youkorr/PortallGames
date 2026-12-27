// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "retro.h"

#include <atomic>
#include <errno.h>
#include <stdarg.h>
#include <string.h>
#include "carte.h"
#include "ecran.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "jpeg.h"
#include "lwip/sockets.h"
#include "manettes.h"
#include "papp/papp.h"
#include "reseau.h"
#include "son.h"

int retro_main(int, char **);                    // client/main.cpp

static const char *TAG = "retro";
static std::atomic<bool> tourne_{false}, fin_demandee{false};
static std::atomic<uint32_t> octets_{0}, images_{0};
static char le_mot[160];

// ── Screen ────────────────────────────────────────────────────────────────
// One surface at a time is all PortallRetro uses. It is never freed: the app gives the same one back twice.
struct papp_surface_t {
  bool ouverte, panneau;
  int w, h, hauteur;         // hauteur: rows in memory, whole blocks of the JPEG engine
  uint16_t *px[2];
  int tient;                 // the one the app draws in
  std::atomic<bool> prise[2];                    // the one being shown
  std::atomic<uint32_t> jpegs;                   // pictures decoded into it
};
static papp_surface_t la_surface;
static QueueHandle_t a_montrer;                  // int: which of the two
static SemaphoreHandle_t montree;

// Shows the ordinary surfaces, so the app decodes the next picture meanwhile.
static void tache_montre(void *) {
  for (int i;;) {
    xQueueReceive(a_montrer, &i, portMAX_DELAY);
    papp_surface_t &s = la_surface;
    ecran::montre_image(s.px[i], s.w, s.h, s.w, s.jpegs >= 2);
    s.prise[i] = false;
    xSemaphoreGive(montree);
  }
}
static void attend_montree(int i) {
  while (la_surface.prise[i]) xSemaphoreTake(montree, pdMS_TO_TICKS(100));
}

bool papp_disp_info(papp_disp_info_t *o) {
  o->width = CARTE_W;
  o->height = CARTE_H;
  o->reserved = 2 | 1 << 8;                      // half a turn, and it takes panel pictures
  return true;
}
void papp_disp_surface_destroy(papp_surface_t *s) {
  if (!s || !s->ouverte) return;
  if (s->panneau) {
    ecran::lache();
  } else {
    for (int i = 0; i < 2; i++) attend_montree(i);
    for (uint16_t *&p : s->px) {
      heap_caps_free(p);
      p = nullptr;
    }
  }
  s->ouverte = false;
}
papp_surface_t *papp_disp_surface_create(const papp_surface_cfg_t *c) {
  papp_surface_t &s = la_surface;
  if (s.ouverte || c->format != PAPP_PIXFMT_RGB565 || c->width < 64 || c->height < 64 || c->width > CARTE_W ||
      c->height > CARTE_H || c->width % 2)
    return nullptr;
  s.w = c->width;
  s.h = c->height;
  s.panneau = c->reserved[0] & 1;
  s.tient = -1;
  s.jpegs = 0;
  if (s.panneau) {
    if (s.w != CARTE_W || s.h != CARTE_H) return nullptr;
    ecran::panneau(true);                        // Tower sends 4:2:2, which the panel reads as it is
  } else {
    s.hauteur = (s.h + 15) / 16 * 16;
    for (uint16_t *&p : s.px) p = (uint16_t *)heap_caps_aligned_calloc(128, 1, (size_t)s.w * s.hauteur * 2 + 128, MALLOC_CAP_SPIRAM);
    if (!s.px[0] || !s.px[1]) {
      for (uint16_t *&p : s.px) {
        heap_caps_free(p);
        p = nullptr;
      }
      return nullptr;
    }
    s.prise[0] = s.prise[1] = false;
  }
  s.ouverte = true;
  return &s;
}
void *papp_disp_lock(papp_surface_t *s, int *pas) {
  if (!s || !s->ouverte) return nullptr;
  *pas = s->w;
  if (s->panneau) return ecran::tampon();
  if (s->tient < 0) {
    static int suivant;
    suivant ^= 1;
    attend_montree(suivant);
    s->tient = suivant;
  }
  return s->px[s->tient];
}
int papp_disp_present(papp_surface_t *s) {
  if (!s || !s->ouverte) return PAPP_E_ARG;
  if (s->panneau) {
    ecran::montre(ecran::tampon());
  } else if (s->tient >= 0) {
    s->prise[s->tient] = true;
    xQueueSend(a_montrer, &s->tient, portMAX_DELAY);
    s->tient = -1;
  }
  if (s->jpegs) images_++;
  return PAPP_E_OK;
}

// ── Fingers ───────────────────────────────────────────────────────────────
static portMUX_TYPE tour = portMUX_INITIALIZER_UNLOCKED;
static retro::Doigt poses[CARTE_DOIGTS];
static int nb_poses;
static bool leves;                               // no finger since the game has the glass
void retro::doigts(const Doigt *d, int n) {
  portENTER_CRITICAL(&tour);
  if (n < 0) leves = false;
  else if (!n) leves = true;
  nb_poses = leves && n > 0 ? n : 0;
  if (nb_poses) memcpy(poses, d, (size_t)n * sizeof *d);
  portEXIT_CRITICAL(&tour);
}
int papp_disp_touch(papp_surface_t *s, papp_touch_point_t *p, int max) {
  if (!s || !s->ouverte) return -1;
  retro::Doigt d[CARTE_DOIGTS];
  portENTER_CRITICAL(&tour);
  const int n = nb_poses;
  memcpy(d, poses, sizeof d);
  portEXIT_CRITICAL(&tour);
  int k = 0;
  for (; k < n && k < max; k++) p[k] = {(uint16_t)(d[k].x * s->w / CARTE_W), (uint16_t)(d[k].y * s->h / CARTE_H), d[k].id};
  return k;
}

// ── Pictures ──────────────────────────────────────────────────────────────
static int decode(const void *jpg, size_t n, uint16_t *out, int pas, size_t place, uint16_t *w, uint16_t *h) {
  papp_surface_t &s = la_surface;
  // The surface has spare rows under it, for the blocks of the last ones.
  if (!s.panneau && s.tient >= 0 && out == s.px[s.tient] && pas == s.w) place = (size_t)s.w * s.hauteur * 2 + 128;
  int lw = 0, lh = 0;
  // Tower's first picture leaves before the app tells it how the panel hangs.
  const bool avant = s.panneau && !s.jpegs && jpeg::decode_tourne(jpg, n, out, &lw, &lh);
  if (!avant && !jpeg::decode(jpg, n, out, pas, place, &lw, &lh)) return PAPP_E_IO;
  s.jpegs++;
  *w = (uint16_t)lw;
  *h = (uint16_t)lh;
  return PAPP_E_OK;
}
const papp_if_codc_t *papp_codc() {
  static const papp_if_codc_t c = {decode};
  return &c;
}

// ── Sound ─────────────────────────────────────────────────────────────────
struct papp_audio_stream_t {
  unsigned rate, voies;
};
papp_audio_stream_t *papp_audio_open(const papp_audio_cfg_t *c) {
  static papp_audio_stream_t s;
  if (c->format != PAPP_AUDIO_S16 || c->channels != 2) return nullptr;
  s = {c->rate, c->channels};                    // not c->latency_ms: the engine finds out how much it needs (reserve.h)
  return &s;
}
void papp_audio_close(papp_audio_stream_t *) {}
int papp_audio_write(papp_audio_stream_t *s, const void *trames, size_t n, uint32_t) {
  son::ecrit((const int16_t *)trames, n, s->rate);
  return (int)n;
}

// ── Pads ──────────────────────────────────────────────────────────────────
bool papp_input_gamepad(int i, papp_gamepad_t *o) { return manettes::joueur(i, o); }

// ── Network ───────────────────────────────────────────────────────────────
struct papp_sock_t {
  int fd;
  uint32_t lit_ms, ecrit_ms;                     // the limits lwIP was given last
};
static int faute() {
  switch (errno) {
    case EAGAIN:
#if EWOULDBLOCK != EAGAIN
    case EWOULDBLOCK:
#endif
    case EINPROGRESS: return PAPP_E_TIMEOUT;
    case ENOMEM:
    case ENOBUFS: return PAPP_E_NOMEM;
    case ENOTCONN: return PAPP_E_NOT_CONNECTED;
    case ECONNREFUSED: return PAPP_E_REFUSED;
    case ECONNRESET:
    case ECONNABORTED: return PAPP_E_RESET;
    default: return PAPP_E_IO;
  }
}
static void limite(papp_sock_t *s, int quoi, uint32_t *connue, uint32_t ms) {
  if (*connue == ms) return;
  *connue = ms;
  if (ms == 0) ms = 1;                           // 0 means for ever to lwIP
  const timeval t = {(time_t)(ms / 1000), (suseconds_t)(ms % 1000 * 1000)};
  setsockopt(s->fd, SOL_SOCKET, quoi, &t, sizeof t);
}
static papp_sock_t *prise(int fd) { return fd < 0 ? nullptr : new papp_sock_t{fd, UINT32_MAX, UINT32_MAX}; }

static void n_info(papp_net_info_t *o) {
  reseau::Etat e;
  reseau::etat(&e);
  *o = {};
  o->state = e.connecte;
  o->rssi = e.rssi;
  o->channel = e.canal;
  memcpy(o->ssid, e.ssid, sizeof o->ssid);
  memcpy(o->mac, e.mac, 6);
  memcpy(o->ip, e.ip, 4);
  memcpy(o->mask, e.masque, 4);
  memcpy(o->gateway, e.passerelle, 4);
}
static int n_up(uint32_t ms) {
  const int64_t fin = esp_timer_get_time() + ms * 1000LL;
  while (!fin_demandee && esp_timer_get_time() < fin)
    if (reseau::attend(200)) return PAPP_E_OK;
  return PAPP_E_TIMEOUT;
}
static papp_sock_t *n_socket(int type, int *err) {
  papp_sock_t *s = prise(socket(AF_INET, type == PAPP_SOCK_UDP ? SOCK_DGRAM : SOCK_STREAM, 0));
  if (err) *err = s ? PAPP_E_OK : faute();
  return s;
}
static int n_bind(papp_sock_t *s, uint16_t port) {
  sockaddr_in a = {};
  a.sin_family = AF_INET;
  a.sin_port = htons(port);
  return bind(s->fd, (const sockaddr *)&a, sizeof a) ? faute() : PAPP_E_OK;
}
static int n_listen(papp_sock_t *s, int n) { return listen(s->fd, n) ? faute() : PAPP_E_OK; }
static papp_sock_t *n_accept(papp_sock_t *s, papp_addr_t *de, uint32_t ms, int *err) {
  sockaddr_in a = {};
  socklen_t n = sizeof a;
  limite(s, SO_RCVTIMEO, &s->lit_ms, ms);
  papp_sock_t *c = prise(accept(s->fd, (sockaddr *)&a, &n));
  if (err) *err = c ? PAPP_E_OK : faute();
  if (c && de) {
    *de = {};
    de->family = PAPP_AF_INET;
    de->port = ntohs(a.sin_port);
    memcpy(de->ip, &a.sin_addr.s_addr, 4);
  }
  return c;
}
static int n_send(papp_sock_t *s, const void *p, size_t len, uint32_t ms) {
  limite(s, SO_SNDTIMEO, &s->ecrit_ms, ms);
  const int n = send(s->fd, p, len, 0);
  return n < 0 ? faute() : n;
}
static int n_recv(papp_sock_t *s, void *p, size_t len, uint32_t ms) {
  limite(s, SO_RCVTIMEO, &s->lit_ms, ms);
  const int n = recv(s->fd, p, len, 0);
  if (n < 0) return faute();
  octets_ += (uint32_t)n;
  return n;
}
static int n_sendto(papp_sock_t *s, const void *p, size_t len, const papp_addr_t *to) {
  sockaddr_in a = {};
  a.sin_family = AF_INET;
  a.sin_port = htons(to->port);
  memcpy(&a.sin_addr.s_addr, to->ip, 4);
  const int n = sendto(s->fd, p, len, 0, (const sockaddr *)&a, sizeof a);
  return n < 0 ? faute() : n;
}
static int n_set_opt(papp_sock_t *s, int opt, int v) {
  const auto met = [s](int niveau, int quoi, int x) { return setsockopt(s->fd, niveau, quoi, &x, sizeof x); };
  int r = -1;
  switch (opt) {
    case PAPP_SO_NODELAY: r = met(IPPROTO_TCP, TCP_NODELAY, v); break;
    case PAPP_SO_KEEPALIVE:                      // v: seconds without a word before the first question
      r = met(SOL_SOCKET, SO_KEEPALIVE, v > 0);
      if (v > 0) r |= met(IPPROTO_TCP, TCP_KEEPIDLE, v) | met(IPPROTO_TCP, TCP_KEEPINTVL, 3) | met(IPPROTO_TCP, TCP_KEEPCNT, 3);
      break;
    case PAPP_SO_BROADCAST: r = met(SOL_SOCKET, SO_BROADCAST, v); break;
    case PAPP_SO_REUSEADDR: r = met(SOL_SOCKET, SO_REUSEADDR, v); break;
    default: return PAPP_E_UNSUPPORTED;
  }
  return r ? faute() : PAPP_E_OK;
}
static void n_close(papp_sock_t *s) {
  if (!s) return;
  close(s->fd);
  delete s;
}
const papp_if_net_t *papp_net() {
  static const papp_if_net_t n = {n_info, n_up,   n_socket, n_bind,    n_listen, n_accept,
                                  n_send, n_recv, n_sendto, n_set_opt, n_close};
  return &n;
}

// ── The rest ──────────────────────────────────────────────────────────────
void *papp_alloc(size_t n, uint32_t, size_t align) { return heap_caps_aligned_alloc(align, n, MALLOC_CAP_SPIRAM); }
void papp_free(void *p) { heap_caps_free(p); }

static TickType_t attente(uint32_t ms) { return ms == PAPP_WAIT_FOREVER ? portMAX_DELAY : pdMS_TO_TICKS(ms); }
papp_queue_t *papp_queue_create(unsigned n, unsigned taille) { return (papp_queue_t *)xQueueCreate(n, taille); }
void papp_queue_destroy(papp_queue_t *q) { vQueueDelete((QueueHandle_t)q); }
bool papp_queue_send(papp_queue_t *q, const void *x, uint32_t ms) { return xQueueSend((QueueHandle_t)q, x, attente(ms)) == pdTRUE; }
bool papp_queue_recv(papp_queue_t *q, void *x, uint32_t ms) { return xQueueReceive((QueueHandle_t)q, x, attente(ms)) == pdTRUE; }
unsigned papp_queue_count(papp_queue_t *q) { return uxQueueMessagesWaiting((QueueHandle_t)q); }

struct papp_thread_t {
  int (*fn)(void *);
  void *arg;
  int rend;
  SemaphoreHandle_t fini;
};
static void fil(void *x) {
  papp_thread_t *t = (papp_thread_t *)x;
  t->rend = t->fn(t->arg);
  xSemaphoreGive(t->fini);
  vTaskDelete(nullptr);
}
papp_thread_t *papp_thread_create(int (*fn)(void *), void *arg, const papp_thread_cfg_t *c) {
  static constexpr UBaseType_t PRIO[] = {3, 6, 12};
  papp_thread_t *t = new papp_thread_t{fn, arg, 0, xSemaphoreCreateBinary()};
  const BaseType_t coeur = c->core < 0 ? tskNO_AFFINITY : c->core;
  if (t->fini && xTaskCreatePinnedToCore(fil, c->name, c->stack_size, t, PRIO[c->prio < 3 ? c->prio : 1], nullptr, coeur) == pdPASS)
    return t;
  if (t->fini) vSemaphoreDelete(t->fini);
  delete t;
  return nullptr;
}
bool papp_thread_join(papp_thread_t *t, uint32_t ms, int *rend) {
  if (xSemaphoreTake(t->fini, attente(ms)) != pdTRUE) return false;
  if (rend) *rend = t->rend;
  vSemaphoreDelete(t->fini);
  delete t;
  return true;
}

int64_t papp_time_us() { return esp_timer_get_time(); }
void papp_delay_ms(uint32_t ms) { vTaskDelay(pdMS_TO_TICKS(ms)); }
bool papp_exit_requested() { return fin_demandee; }
void papp_log(const char *fmt, ...) {
  char s[200];
  va_list a;
  va_start(a, fmt);
  vsnprintf(s, sizeof s, fmt, a);
  va_end(a);
  ESP_LOGI(TAG, "%s", s);
}
void papp_ui_message(const char *, const char *texte) {
  // What the app says there, it says in English: these are the two that can happen here.
  strlcpy(le_mot, strstr(texte, "network") ? "Pas de Wi-Fi : PortallRetro a besoin du réseau." : texte, sizeof le_mot);
}

// ── Start and end ─────────────────────────────────────────────────────────
namespace retro {
static void tache(void *) {
  ecran::jeu(true);
  const int r = retro_main(0, nullptr);
  ESP_LOGI(TAG, "PortallRetro ended (%d)", r);
  papp_disp_surface_destroy(&la_surface);
  ecran::jeu(false);
  tourne_ = false;
  vTaskDelete(nullptr);
}
void prepare() {
  a_montrer = xQueueCreate(2, sizeof(int));
  montree = xSemaphoreCreateBinary();
  xTaskCreate(tache_montre, "montre", 6144, nullptr, 7, nullptr);
}
bool lance() {
  if (tourne_.exchange(true)) return false;
  fin_demandee = false;
  le_mot[0] = 0;
  doigts(nullptr, -1);
  if (xTaskCreate(tache, "portallretro", 16384, nullptr, 6, nullptr) == pdPASS) return true;
  strlcpy(le_mot, "Pas assez de mémoire pour PortallRetro.", sizeof le_mot);
  tourne_ = false;
  return false;
}
void quitte() { fin_demandee = true; }
bool tourne() { return tourne_; }
const char *version() { return PAPP_APP_VERSION; }
const char *mot() { return le_mot; }
uint32_t octets() { return octets_; }
uint32_t images() { return images_; }
}  // namespace retro
