// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// PortallOS on a PC: main/ unchanged, with this in place of the board, of its Wi-Fi chip and of its Bluetooth dongle,
// and the PC's own network. maquette.py builds and drives it: one order a line, one answer a line.
#include <stdio.h>
#include <jpeglib.h>
#include <setjmp.h>
#include <signal.h>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include "faux.h"
#include "bluetooth.h"
#include "debit.h"
#include "carte.h"
#include "manettes.h"
#include "reseau.h"

using namespace std;
extern "C" void app_main(void);

static string DOSSIER;               // pictures, settings and the memory card
static atomic<int> fautes{0};
static const char *attendue = "";    // the one error line this start must have in its log
__attribute__((format(printf, 1, 2))) static void FAUTE(const char *fmt, ...) {
  fautes++;
  va_list a;
  va_start(a, fmt);
  fputs("FAUTE ", stderr);
  vfprintf(stderr, fmt, a);
  fputc('\n', stderr);
  va_end(a);
}

int64_t esp_timer_get_time() {
  static const auto debut = chrono::steady_clock::now();
  return chrono::duration_cast<chrono::microseconds>(chrono::steady_clock::now() - debut).count() + 1;
}
static void dors(int64_t us) { this_thread::sleep_for(chrono::microseconds(us)); }

// ── Log ───────────────────────────────────────────────────────────────────
static vprintf_like_t sortie = [](const char *f, va_list a) { return vfprintf(stderr, f, a); };
vprintf_like_t esp_log_set_vprintf(vprintf_like_t f) { return exchange(sortie, f); }
void faux_log(char niveau, const char *tag, const char *fmt, ...) {
  char s[400], l[500];
  va_list a;
  va_start(a, fmt);
  vsnprintf(s, sizeof s, fmt, a);
  va_end(a);
  snprintf(l, sizeof l, "%c (%u) %s: %s\n", niveau, (unsigned)(esp_timer_get_time() / 1000), tag, s);
  const auto dit = [](const char *f, ...) {
    va_list b;
    va_start(b, f);
    sortie(f, b);
    va_end(b);
  };
  dit("%s", l);
  if (niveau == 'E' && strcmp(s, attendue)) FAUTE("dans le journal : %s", s);
}
const char *esp_err_to_name(esp_err_t e) {
  static thread_local char s[16];
  snprintf(s, sizeof s, "0x%x", e);
  return s;
}
#if __GLIBC__ == 2 && __GLIBC_MINOR__ < 38
size_t strlcpy(char *d, const char *s, size_t n) {
  const size_t k = strlen(s);
  if (n) {
    const size_t c = k < n ? k : n - 1;
    memcpy(d, s, c);
    d[c] = 0;
  }
  return k;
}
#endif

// ── FreeRTOS, on the PC's threads ─────────────────────────────────────────
struct FauxQueue {
  size_t n, taille;
  bool verrou;
  deque<vector<uint8_t>> d;
  mutex m;
  condition_variable c;
};
template <class F> static bool attend(FauxQueue *q, unique_lock<mutex> &l, TickType_t t, F f) {
  if (t == 0) return f();
  if (t == portMAX_DELAY) {
    if (q->verrou && !q->c.wait_for(l, chrono::seconds(20), f)) {        // nobody holds a lock that long
      FAUTE("verrou garde plus de 20 s");
      _exit(4);
    }
    q->c.wait(l, f);
    return true;
  }
  return q->c.wait_for(l, chrono::milliseconds(t), f);
}
static atomic<int> files{0}, fils{0};
QueueHandle_t xQueueCreate(unsigned n, unsigned taille) {
  files++;
  auto *q = new FauxQueue{};
  q->n = n;
  q->taille = taille;
  return q;
}
void vQueueDelete(QueueHandle_t q) {
  files--;
  delete q;
}
BaseType_t xQueueSend(QueueHandle_t q, const void *x, TickType_t t) {
  unique_lock<mutex> l(q->m);
  if (!attend(q, l, t, [&] { return q->d.size() < q->n; })) return pdFALSE;
  const auto *b = (const uint8_t *)x;
  q->d.emplace_back(b, b + q->taille);
  q->c.notify_all();
  return pdTRUE;
}
BaseType_t xQueueReceive(QueueHandle_t q, void *x, TickType_t t) {
  unique_lock<mutex> l(q->m);
  if (!attend(q, l, t, [&] { return !q->d.empty(); })) return pdFALSE;
  if (q->taille) memcpy(x, q->d.front().data(), q->taille);
  q->d.pop_front();
  q->c.notify_all();
  return pdTRUE;
}
UBaseType_t uxQueueMessagesWaiting(QueueHandle_t q) {
  lock_guard<mutex> l(q->m);
  return (UBaseType_t)q->d.size();
}
SemaphoreHandle_t xSemaphoreCreateBinary() { return xQueueCreate(1, 0); }
SemaphoreHandle_t xSemaphoreCreateMutex() {
  auto *q = xQueueCreate(1, 0);
  q->verrou = true;
  xSemaphoreGive(q);
  return q;
}
BaseType_t xSemaphoreTake(SemaphoreHandle_t s, TickType_t t) { return xQueueReceive(s, nullptr, t); }
BaseType_t xSemaphoreGive(SemaphoreHandle_t s) { return xQueueSend(s, "", 0); }
void vSemaphoreDelete(SemaphoreHandle_t s) { vQueueDelete(s); }
struct Fin {};
// A task: a thread on a painted stack, to see how much of it is ever used (order "piles"; a PC needs more than the P4).
struct Tache {
  void (*f)(void *);
  void *x;
  string nom;
  uint32_t pile;
};
static constexpr size_t PILE = 1 << 20;
static mutex piles_m;
static map<string, pair<uint32_t, size_t>> piles;          // asked for, used at most
static map<uint8_t *, Tache *> vivantes;
static void mesure_pile(const uint8_t *p, const Tache &t) {
  size_t k = 0;
  while (k < PILE && p[k] == 0x5a) k++;
  auto &m = piles[t.nom];
  m = {t.pile, max(m.second, PILE - k)};
}
BaseType_t xTaskCreatePinnedToCore(void (*f)(void *), const char *nom, uint32_t pile, void *x, UBaseType_t, TaskHandle_t *, BaseType_t) {
  fils++;
  auto *t = new Tache{f, x, nom, pile};
  auto *p = (uint8_t *)aligned_alloc(4096, PILE);
  memset(p, 0x5a, PILE);
  {
    lock_guard<mutex> l(piles_m);
    vivantes[p] = t;
  }
  pthread_attr_t a;
  pthread_attr_init(&a);
  pthread_attr_setstack(&a, p, PILE);
  pthread_t h;
  pthread_create(&h, &a, [](void *v) -> void * {
    auto *t = (Tache *)v;
    try {
      t->f(t->x);
      FAUTE("la tache %s est sortie sans vTaskDelete", t->nom.c_str());
    } catch (const Fin &) {
    }
    fils--;
    return nullptr;
  }, t);
  thread([=] {                       // its stack is read once it is over
    pthread_join(h, nullptr);
    lock_guard<mutex> l(piles_m);
    mesure_pile(p, *t);
    vivantes.erase(p);
    free(p);
    delete t;
  }).detach();
  return pdPASS;
}
void vTaskDelete(TaskHandle_t) { throw Fin(); }
void vTaskDelay(TickType_t t) { dors(t * 1000LL); }
uint32_t ulTaskGetIdleRunTimeCounterForCore(int coeur) {   // busy 30 % and 60 %
  return (uint32_t)(esp_timer_get_time() * (coeur ? 4 : 7) / 10);
}
static recursive_mutex critique;
void portENTER_CRITICAL(portMUX_TYPE *) { critique.lock(); }
void portEXIT_CRITICAL(portMUX_TYPE *) { critique.unlock(); }

// ── Memory: never clean, counted ──────────────────────────────────────────
static atomic<int> blocs{0};
static void *memoire(size_t a, size_t n, bool propre) {
  a = a < 16 ? 16 : a;
  void *p = aligned_alloc(a, (n + a - 1) / a * a);
  if (!p) return nullptr;
  blocs++;
  return memset(p, propre ? 0 : 0xa5, n);
}
void *heap_caps_malloc(size_t n, unsigned) { return memoire(16, n, false); }
void *heap_caps_calloc(size_t k, size_t n, unsigned) { return memoire(16, k * n, true); }
void *heap_caps_aligned_alloc(size_t a, size_t n, unsigned) { return memoire(a, n, false); }
void *heap_caps_aligned_calloc(size_t a, size_t k, size_t n, unsigned) { return memoire(a, k * n, true); }
void heap_caps_free(void *p) {
  if (p) blocs--;
  free(p);
}
size_t heap_caps_get_free_size(unsigned) { return 200000; }
size_t heap_caps_get_minimum_free_size(unsigned) { return 150000; }
size_t heap_caps_get_largest_free_block(unsigned) { return 100000; }

// ── Which program runs ────────────────────────────────────────────────────
static bool en_essai;                // not kept yet
static bool seul;                    // no other launcher in the flash
static bool plante;                  // the start before this one ended in a crash
static string suite = "aucune";      // what the next start would run
esp_reset_reason_t esp_reset_reason() { return plante ? ESP_RST_PANIC : ESP_RST_SW; }
extern "C" char __start_rtc_noinit[], __stop_rtc_noinit[];
static void rtc(bool garde) {        // anything at all is in it after a power cut
  const string nom = DOSSIER + "/rtc.bin";
  const size_t n = (size_t)(__stop_rtc_noinit - __start_rtc_noinit);
  FILE *f = fopen(nom.c_str(), garde ? "wb" : "rb");
  if (garde) fwrite(__start_rtc_noinit, 1, n, f);
  else if (!f || fread(__start_rtc_noinit, 1, n, f) != n) memset(__start_rtc_noinit, 0xa5, n);
  if (f) fclose(f);
}
static void finit(int code) {
  rtc(true);
  printf("REDEMARRE %s\n", suite.c_str());
  fflush(stdout);
  _exit(fautes ? 1 : code);
}
void esp_restart() {
  finit(42);
  abort();
}
const esp_app_desc_t *esp_app_get_description() {
  static const esp_app_desc_t d = {"PortallOS-" VERSION};
  return &d;
}
int esp_app_get_elf_sha256(char *d, size_t n) { return snprintf(d, n, "0123456789abcdef"); }
static const esp_partition_t ici_meme{0}, l_autre{1};
const esp_partition_t *esp_ota_get_running_partition() { return &ici_meme; }
const esp_partition_t *esp_ota_get_next_update_partition(const esp_partition_t *) { return &l_autre; }
esp_err_t esp_ota_get_state_partition(const esp_partition_t *, esp_ota_img_states_t *s) {
  *s = en_essai ? ESP_OTA_IMG_PENDING_VERIFY : ESP_OTA_IMG_VALID;
  return ESP_OK;
}
esp_err_t esp_ota_get_partition_description(const esp_partition_t *p, esp_app_desc_t *d) {
  if (seul || p != &l_autre) return ESP_ERR_NOT_FOUND;
  strlcpy(d->version, "0.52.0", sizeof d->version);
  return ESP_OK;
}
esp_err_t esp_ota_set_boot_partition(const esp_partition_t *p) {
  suite = p == &l_autre ? "autre" : "ici";
  return ESP_OK;
}
esp_err_t esp_ota_mark_app_valid_cancel_rollback() {
  en_essai = false;
  suite = "ici";
  return ESP_OK;
}
esp_err_t esp_ota_mark_app_invalid_rollback_and_reboot() {
  if (seul) return ESP_FAIL;
  suite = "autre";
  finit(42);
  return ESP_FAIL;
}

// ── Settings: a file a value ──────────────────────────────────────────────
static mutex nvs_m;
static map<int, string> ouverts;
static string valeur(nvs_handle_t h, const char *nom) { return DOSSIER + "/nvs." + ouverts.at(h) + "." + nom; }
esp_err_t nvs_flash_init() { return ESP_OK; }
esp_err_t nvs_open(const char *espace, int, nvs_handle_t *h) {
  static int n;
  lock_guard<mutex> l(nvs_m);
  ouverts[*h = ++n] = espace;
  return ESP_OK;
}
void nvs_close(nvs_handle_t h) {
  lock_guard<mutex> l(nvs_m);
  if (!ouverts.erase(h)) FAUTE("nvs_close");
}
esp_err_t nvs_commit(nvs_handle_t) { return ESP_OK; }
esp_err_t nvs_get_str(nvs_handle_t h, const char *nom, char *v, size_t *n) {
  lock_guard<mutex> l(nvs_m);
  FILE *f = fopen(valeur(h, nom).c_str(), "rb");
  if (!f) return ESP_ERR_NOT_FOUND;
  const size_t k = fread(v, 1, *n, f);
  fclose(f);
  if (k == *n) return ESP_FAIL;
  v[k] = 0;
  *n = k + 1;
  return ESP_OK;
}
esp_err_t nvs_set_str(nvs_handle_t h, const char *nom, const char *v) {
  lock_guard<mutex> l(nvs_m);
  FILE *f = fopen(valeur(h, nom).c_str(), "wb");
  fputs(v, f);
  fclose(f);
  return ESP_OK;
}
esp_err_t nvs_get_u8(nvs_handle_t h, const char *nom, uint8_t *v) {
  char s[8];
  size_t n = sizeof s;
  const esp_err_t e = nvs_get_str(h, nom, s, &n);
  if (e == ESP_OK) *v = (uint8_t)atoi(s);
  return e;
}
esp_err_t nvs_set_u8(nvs_handle_t h, const char *nom, uint8_t v) { return nvs_set_str(h, nom, to_string(v).c_str()); }

// ── The panel: 60 pictures a second, out of three buffers ─────────────────
static vector<uint8_t> memoires[CARTE_TAMPONS];
static uint8_t *tampons[CARTE_TAMPONS];
static mutex dalle_m;
static condition_variable dalle_c;
static int sur_la_dalle = 0, ensuite = 0;
static bool yuv_;
static atomic<int> lumiere{0}, montres{0}, formats{0};
static bool change_de_format;        // all black meanwhile: not the program's fault
static uint64_t somme(int i) {
  const uint64_t *p = (const uint64_t *)tampons[i];
  uint64_t s = 1469598103934665603ull;
  for (int k = 0; k < CARTE_OCTETS / 8; k += 4) s = (s ^ p[k] ^ p[k + 1] << 1 ^ p[k + 2] << 2 ^ p[k + 3] << 3) * 1099511628211ull;
  return s;
}
static void dalle() {
  uint64_t avant = 0;
  for (int tour = 0;; tour++) {
    dors(16667);
    lock_guard<mutex> l(dalle_m);
    // What the glass showed must not have changed under it.
    if (tour && !change_de_format && somme(sur_la_dalle) != avant) FAUTE("un tampon affiche a ete ecrit");
    change_de_format = false;
    sur_la_dalle = ensuite;
    avant = somme(sur_la_dalle);
    dalle_c.notify_all();
  }
}
esp_err_t carte_ecran(bool yuv) {
  for (int i = 0; i < CARTE_TAMPONS; i++) {
    memoires[i].assign(CARTE_OCTETS + 128, 0);
    tampons[i] = (uint8_t *)(((uintptr_t)memoires[i].data() + 127) / 128 * 128);
  }
  yuv_ = !yuv;
  carte_format(yuv);
  thread(dalle).detach();
  return ESP_OK;
}
void carte_format(bool yuv) {
  if (yuv == yuv_) return;
  dors(260000);
  lock_guard<mutex> l(dalle_m);
  formats++;
  yuv_ = yuv;
  // The glass goes dark: this is no fault of the program.
  for (uint8_t *t : tampons)
    for (int k = 0; k < CARTE_OCTETS; k += 4) memcpy(t + k, yuv ? "\x80\0\x80\0" : "\0\0\0\0", 4);
  sur_la_dalle = ensuite = 0;
  change_de_format = true;
}
bool carte_yuv() { return yuv_; }
uint8_t *carte_tampon(int i) { return tampons[i]; }
int carte_ou(const void *p) {
  for (int i = 0; i < CARTE_TAMPONS; i++)
    if (tampons[i] && (const uint8_t *)p >= tampons[i] && (const uint8_t *)p < tampons[i] + CARTE_OCTETS) return i;
  return -1;
}
int carte_visible() {
  lock_guard<mutex> l(dalle_m);
  return ensuite;
}
bool carte_attend(uint32_t ms) {
  unique_lock<mutex> l(dalle_m);
  return dalle_c.wait_for(l, chrono::milliseconds(ms), [] { return sur_la_dalle == ensuite; });
}
int carte_libre(int pris) {
  unique_lock<mutex> l(dalle_m);
  for (int essai = 0; essai < 3; essai++) {
    for (int i = 0; i < CARTE_TAMPONS; i++)
      if (i != sur_la_dalle && i != ensuite && i != pris) return i;
    dalle_c.wait_for(l, chrono::milliseconds(50));
  }
  FAUTE("aucun tampon libre (pris %d)", pris);
  return pris == 0;
}
void carte_montre(int i) {
  carte_attend(50);
  lock_guard<mutex> l(dalle_m);
  if (i < 0 || i >= CARTE_TAMPONS) return FAUTE("tampon %d", i);
  ensuite = i;
  montres++;
}
void carte_lumiere(int pct) { lumiere = pct; }

// ── The glass, the memory card ────────────────────────────────────────────
static mutex doigts_m;
static vector<carte_doigt_t> doigts;
esp_err_t carte_toucher() { return ESP_OK; }
int carte_doigts(carte_doigt_t *d) {
  lock_guard<mutex> l(doigts_m);
  copy(doigts.begin(), doigts.end(), d);
  return (int)doigts.size();
}
// main/ opens /sd/...: maquette.py makes a link there.
static atomic<bool> carte_la{true}, montee{false}, puce_lancee{false};
esp_err_t carte_sd(const char *) {
  if (puce_lancee) FAUTE("la carte memoire apres la puce Wi-Fi");
  if (!carte_la) return ESP_FAIL;
  montee = true;
  return ESP_OK;
}
void carte_sd_range(const char *) { montee = false; }
FILE *faux_fopen(const char *nom, const char *mode) {
  if (strncmp(nom, "/sd/", 4)) FAUTE("fichier hors de la carte : %s", nom);
  if (!montee) return nullptr;
  return fopen((DOSSIER + nom).c_str(), mode);
}

// ── The JPEG engine, with the rules of ESP-IDF 5.5.6's driver ─────────────
struct Erreur {
  jpeg_error_mgr m;
  jmp_buf j;
};
static void sort_de_la(j_common_ptr p) { longjmp(((Erreur *)p->err)->j, 1); }
static atomic<int> jpegs{0};
esp_err_t jpeg_new_decoder_engine(const jpeg_decode_engine_cfg_t *, jpeg_decoder_handle_t *h) {
  static int moteurs;
  if (moteurs++) FAUTE("deuxieme moteur JPEG");
  *h = (jpeg_decoder_handle_t)&moteurs;
  return ESP_OK;
}
static bool entete(jpeg_decompress_struct &c, jpeg_decode_picture_info_t *i) {
  jpeg_read_header(&c, TRUE);
  i->width = c.image_width;
  i->height = c.image_height;
  const int h = c.comp_info[0].h_samp_factor, v = c.comp_info[0].v_samp_factor;
  i->sample_method = c.num_components == 1 ? JPEG_DOWN_SAMPLING_GRAY : h == 1 ? JPEG_DOWN_SAMPLING_YUV444 :
                     v == 1 ? JPEG_DOWN_SAMPLING_YUV422 : JPEG_DOWN_SAMPLING_YUV420;
  return !c.progressive_mode;
}
esp_err_t jpeg_decoder_get_info(const uint8_t *jpg, uint32_t n, jpeg_decode_picture_info_t *i) {
  jpeg_decompress_struct c;
  Erreur e;
  c.err = jpeg_std_error(&e.m);
  e.m.error_exit = sort_de_la;
  if (!n || setjmp(e.j)) {
    if (n) jpeg_destroy_decompress(&c);
    return ESP_ERR_INVALID_ARG;
  }
  jpeg_create_decompress(&c);
  jpeg_mem_src(&c, jpg, n);
  const bool ok = entete(c, i);
  jpeg_destroy_decompress(&c);
  return ok ? ESP_OK : ESP_ERR_NOT_SUPPORTED;
}
esp_err_t jpeg_decoder_process(jpeg_decoder_handle_t, const jpeg_decode_cfg_t *cfg, const uint8_t *jpg, uint32_t n, uint8_t *out,
                               uint32_t place, uint32_t *ecrits) {
  static atomic<int> dedans{0};
  if (dedans++) FAUTE("deux images a la fois dans le moteur JPEG");
  struct Sort {
    ~Sort() { dedans--; }
  } sort;
  if ((uintptr_t)jpg % 16 || (uintptr_t)out % 128 || place % 128) {
    FAUTE("JPEG mal aligne : %p -> %p, %u", (const void *)jpg, (void *)out, place);
    return ESP_ERR_INVALID_ARG;
  }
  jpeg_decompress_struct c;
  Erreur e;
  c.err = jpeg_std_error(&e.m);
  e.m.error_exit = sort_de_la;
  auto rang = make_unique<vector<uint8_t>>();
  if (setjmp(e.j)) {
    jpeg_destroy_decompress(&c);
    return ESP_ERR_INVALID_STATE;
  }
  jpeg_create_decompress(&c);
  jpeg_mem_src(&c, jpg, n);
  jpeg_decode_picture_info_t i;
  if (!entete(c, &i)) longjmp(e.j, 1);
  const uint32_t mw = 8u * c.max_h_samp_factor, mh = 8u * c.max_v_samp_factor;
  const uint32_t w = (i.width + mw - 1) / mw * mw, h = (i.height + mh - 1) / mh * mh;
  const bool yuv = cfg->output_format == JPEG_DECODE_OUT_FORMAT_YUV422;
  const uint32_t octets = cfg->output_format == JPEG_DECODE_OUT_FORMAT_RGB888 ? 3 : 2;
  if (yuv && i.sample_method != JPEG_DOWN_SAMPLING_YUV422) {
    FAUTE("le moteur JPEG ne sort du YUV 4:2:2 que d'une image 4:2:2");
    longjmp(e.j, 1);
  }
  if (w * h * octets > place) {
    FAUTE("tampon trop petit : %ux%u dans %u", w, h, place);
    longjmp(e.j, 1);
  }
  *ecrits = w * h * octets;
  c.out_color_space = yuv ? JCS_YCbCr : JCS_RGB;
  jpeg_start_decompress(&c);
  rang->resize(i.width * 3 + 8);
  while (c.output_scanline < c.output_height) {
    uint8_t *o = out + (size_t)c.output_scanline * w * octets;
    const uint8_t *r = rang->data();
    JSAMPROW l = rang->data();
    jpeg_read_scanlines(&c, &l, 1);
    if (yuv) {
      for (uint32_t x = 0; x + 1 < i.width; x += 2, r += 6, o += 4) {
        o[0] = (uint8_t)((r[1] + r[4] + 1) / 2);
        o[1] = r[0];
        o[2] = (uint8_t)((r[2] + r[5] + 1) / 2);
        o[3] = r[3];
      }
    } else if (octets == 2) {
      for (uint32_t x = 0; x < i.width; x++, r += 3, o += 2) {
        const uint16_t v = (uint16_t)((r[0] >> 3) << 11 | (r[1] >> 2) << 5 | r[2] >> 3);
        memcpy(o, &v, 2);
      }
    } else {
      for (uint32_t x = 0; x < i.width; x++, r += 3, o += 3) o[0] = r[2], o[1] = r[1], o[2] = r[0];
    }
  }
  jpeg_finish_decompress(&c);
  jpeg_destroy_decompress(&c);
  jpegs++;
  return ESP_OK;
}

// ── The scaler ────────────────────────────────────────────────────────────
esp_err_t ppa_register_client(const ppa_client_config_t *, ppa_client_handle_t *h) {
  static int x;
  *h = (ppa_client_handle_t)&x;
  return ESP_OK;
}
esp_err_t ppa_do_scale_rotate_mirror(ppa_client_handle_t, const ppa_srm_oper_config_t *c) {
  const int w = c->in.block_w, h = c->in.block_h, sx = (int)lround(c->scale_x * 16), sy = (int)lround(c->scale_y * 16);
  const int lw = w * sx / 16, lh = h * sy / 16;
  const bool bon = (uintptr_t)c->out.buffer % 128 == 0 && c->out.buffer_size % 128 == 0 && sx == c->scale_x * 16 && sy == c->scale_y * 16 &&
                   sx >= 1 && sx < 256 * 16 && c->out.block_offset_x + lw <= c->out.pic_w && c->out.block_offset_y + lh <= c->out.pic_h &&
                   c->in.block_offset_x + w <= c->in.pic_w && c->in.block_offset_y + h <= c->in.pic_h &&
                   c->out.pic_w * c->out.pic_h * 2 <= c->out.buffer_size && c->rotation_angle == PPA_SRM_ROTATION_ANGLE_180 && !yuv_;
  if (!bon) {
    FAUTE("demande refusee par le PPA (%dx%d, %d/16 et %d/16)", w, h, sx, sy);
    return ESP_ERR_INVALID_ARG;
  }
  for (int y = 0; y < lh; y++) {
    const uint16_t *s = (const uint16_t *)c->in.buffer + (size_t)(c->in.block_offset_y + y * 16 / sy) * c->in.pic_w + c->in.block_offset_x;
    uint16_t *d = (uint16_t *)c->out.buffer + (size_t)(c->out.block_offset_y + lh - 1 - y) * c->out.pic_w + c->out.block_offset_x + lw - 1;
    for (int x = 0; x < lw; x++) *d-- = s[x * 16 / sx];
  }
  return ESP_OK;
}

// ── Network ───────────────────────────────────────────────────────────────
static mutex annonce_m;
static string annonce;               // what the app tells the house
ssize_t faux_sendto(int fd, const void *b, size_t n, int drapeaux, const sockaddr *a, socklen_t k) {
  const auto *q = (const sockaddr_in *)a;
  if (q->sin_addr.s_addr != INADDR_BROADCAST) return sendto(fd, b, n, drapeaux, a, k);
  int oui = 0;
  socklen_t l = sizeof oui;
  getsockopt(fd, SOL_SOCKET, SO_BROADCAST, &oui, &l);
  if (!oui) FAUTE("annonce sans SO_BROADCAST");
  lock_guard<mutex> v(annonce_m);
  annonce.assign((const char *)b, n);            // and nothing leaves this PC
  return (ssize_t)n;
}
// The measuring bench: a port of its own for each board on this PC. There and in the speed test, bytes go at the radio's pace.
static double mbits_radio();
static int port_du_banc = 5030;
int faux_bind(int fd, const sockaddr *a, socklen_t k) {
  sockaddr_in b = *(const sockaddr_in *)a;
  if (b.sin_port == htons(5030)) b.sin_port = htons((uint16_t)port_du_banc);
  return bind(fd, (const sockaddr *)&b, k);
}
ssize_t faux_recv(int fd, void *b, size_t n, int drapeaux) {
  sockaddr_in a = {};
  socklen_t k = sizeof a;
  getsockname(fd, (sockaddr *)&a, &k);
  const ssize_t r = recv(fd, b, n, drapeaux);
  if ((ntohs(a.sin_port) == port_du_banc || debit::court()) && r > 1000) dors((int64_t)((double)r * 8 / mbits_radio()));
  return r;
}
ssize_t faux_send(int fd, const void *b, size_t n, int drapeaux) {
  if (debit::court() && n > 1000) dors((int64_t)((double)n * 8 / (.9 * mbits_radio())));
  return send(fd, b, n, drapeaux);
}
// The public servers, all of them on this PC: maquette.py says where they are and how long their name takes to be found.
struct Nom {
  int ms;                            // 0: known already
  uint32_t ip;                       // 0: there is no such name
};
static mutex coeur;
static atomic<bool> coeur_pris{false};
static map<string, Nom> noms;
static map<uint32_t, uint16_t> portes;
void faux_coeur(bool pris) {
  if (pris) coeur.lock();
  coeur_pris = pris;
  if (!pris) coeur.unlock();
}
err_t dns_gethostbyname_addrtype(const char *nom, ip_addr_t *a, dns_found_callback trouve, void *x, uint8_t) {
  if (!coeur_pris) FAUTE("un nom demande sans le verrou de lwIP");
  if (!noms.count(nom)) FAUTE("nom inattendu : %s", nom);
  const Nom n = noms[nom];
  a->ip4.addr = n.ip;
  if (!n.ms) return ERR_OK;
  thread([=, dit = string(nom)] {
    dors(n.ms * 1000LL);
    const ip_addr_t r = {{n.ip}};
    faux_coeur(true);
    trouve(dit.c_str(), n.ip ? &r : nullptr, x);
    faux_coeur(false);
  }).detach();
  return ERR_INPROGRESS;
}
int faux_connect(int fd, const sockaddr *a, socklen_t k) {
  sockaddr_in b = *(const sockaddr_in *)a;
  faux_coeur(true);
  if (b.sin_port != htons(80) || !portes.count(b.sin_addr.s_addr)) FAUTE("connexion inattendue");
  b.sin_port = htons(portes[b.sin_addr.s_addr]);
  faux_coeur(false);
  const int place = 32 * 1024;       // Linux doubles it: the board's 64 KB
  setsockopt(fd, SOL_SOCKET, SO_SNDBUF, &place, sizeof place);
  return connect(fd, (const sockaddr *)&b, k);
}
namespace reseau {
static mutex m;
static condition_variable c;
static Etat e;
static bool garde_ = true;
static int dbm_ = 20;
static void met(bool oui) {
  lock_guard<mutex> l(m);
  if (e.connecte && !oui) e.coupures++, e.raison = 200;
  e.connecte = oui && e.connu;
  memcpy(e.ip, e.connecte ? "\x7f\0\0\1" : "\0\0\0\0", 4);
  strlcpy(e.ip_dite, e.connecte ? "127.0.0.1" : "", sizeof e.ip_dite);
  c.notify_all();
}
void lance(const char *ssid, const char *secret, const Reception &essai) {
  puce_lancee = true;
  lock_guard<mutex> l(m);
  e.d_essai = essai.fenetre;
  e.reception = e.d_essai ? essai : Reception{16, 64, 32};
  strlcpy(e.ssid, ssid, sizeof e.ssid);
  e.connu = ssid[0];
  e.lance = true;
  if (ssid[0] && strcmp(secret, "un secret ")) FAUTE("mauvais mot de passe");
  thread([] {
    dors(500000);
    {
      lock_guard<mutex> k(m);
      e.puce = true;
      e.canal = 13;
      e.rssi = -55;
      memcpy(e.mac, "\x10\x11\x12\x13\x14\x15", 6);
    }
    dors(500000);
    met(true);
  }).detach();
}
void etat(Etat *o) {
  lock_guard<mutex> l(m);
  *o = e;
}
bool attend(uint32_t ms) {
  unique_lock<mutex> l(m);
  return c.wait_for(l, chrono::milliseconds(ms), [] { return e.connecte; });
}
void discret(bool) {}
bool puissance(int dbm) {
  dbm_ = dbm;
  return true;
}
void garde(int oui) { garde_ = oui; }          // -1 as well: as usual
Envois envois() { return {(uint32_t)(esp_timer_get_time() / 1000), garde_ ? 0u : (uint32_t)(esp_timer_get_time() / 1000000), 12, garde_}; }
}  // namespace reseau

// ── Bluetooth: a speaker, and an Android pad with its own descriptor ──────
namespace bluetooth {
static mutex m;
static atomic<Cle> etat_cle{Cle::PRETE};
static bool enceinte_ = true, manette_ = true;
static bool cle() { return etat_cle == Cle::PRETE; }
static void met_cle(const string &x) {
  static const map<string, Cle> cles = {{"absente", Cle::ABSENTE}, {"demarre", Cle::DEMARRE}, {"prete", Cle::PRETE}, {"autre", Cle::AUTRE},
                                        {"bloquee", Cle::BLOQUEE}, {"muette", Cle::MUETTE}, {"programme", Cle::PROGRAMME}};
  if (cles.count(x)) etat_cle = cles.at(x);
  else FAUTE("cle %s", x.c_str());
}
static Son le_son = Son::LIBRE;
static Air l_air, le_choix;
static Muet le_muet = Muet::NON;
static bool csr;                     // it says how strong it sends, and lets itself be told
static int8_t dbm_du_lien = 4;       // of the link that is up: a new one takes the dongle's
static bool sonne();
static Trafic donne;
static double reste_usb, reste_radio;
static int64_t donne_a;
static void debite() {               // 41 000 bytes a second of sound, for the radio or in its place
  const int64_t t = esp_timer_get_time();
  const double son = sonne() ? (double)(t - donne_a) * (l_air.bitpool ? 0.0286 : 0.041) : 0;
  donne_a = t;
  reste_usb += le_muet == Muet::TOUT ? 0 : son;
  reste_radio += le_muet == Muet::NON ? son : 0;
  donne = {(uint32_t)reste_usb, (uint32_t)reste_radio};
}
Trafic trafic() {
  lock_guard<mutex> l(m);
  debite();
  return donne;
}
using esphome::usb_bluetooth::Reserve;
static Reserve reserve;
static uint32_t attente_, coupures_vues;           // bytes
static int64_t quand, dernier_son;
static uint64_t recus, jetes;
static int plus_haut;
static void coule() {                // as Bluedroid asks the engine: 10 or 11 times 512 bytes, every 30 ms
  static uint32_t reste;
  const int64_t t = esp_timer_get_time();
  if (t - quand > 5000000) quand = t - 5000000;
  for (; t - quand >= 30000; quand += 30000)
    for (reste += 5292; reste >= 512; reste -= 512) {
      const Reserve::Part p = reserve.take(attente_, 512);
      attente_ -= p.skip + p.play;
      jetes += p.skip;
    }
}
void joue(const int16_t *trames, size_t n) {
  lock_guard<mutex> l(m);
  volatile int16_t lu = trames[2 * n - 1];
  (void)lu;
  coule();
  dernier_son = esp_timer_get_time();
  recus += n * 4;
  attente_ += (uint32_t)n * 4;
  if (attente_ > Reserve::RING - 4) {
    jetes += attente_ - (Reserve::RING - 4);
    attente_ = Reserve::RING - 4;
  }
  if ((int)attente_ > plus_haut) plus_haut = (int)attente_;
}
bool enceinte_la() {
  lock_guard<mutex> l(m);
  return cle() && enceinte_;
}
Attente attente() {
  lock_guard<mutex> l(m);
  coule();
  return {attente_, reserve.aim(), reserve.breaks()};
}
void etat(Etat *e) {
  *e = {};
  lock_guard<mutex> l(m);
  e->cle = etat_cle;
  if (cle()) strlcpy(e->cle_dite, "ESP32 2.0.0, Bluetooth 4.2", sizeof e->cle_dite);
  if (e->cle == Cle::COUPEE) return;
  e->vid = 0x0403;
  e->pid = 0x6001;
  e->le = e->serie = true;
  e->trous = 12;
  e->joue = sonne();
  strlcpy(e->enceintes[0].nom, "Enceinte du salon", sizeof e->enceintes[0].nom);
  e->enceintes[0].la = cle() && enceinte_;
  e->enceintes[0].choisi = true;
  e->enceintes[0].batterie = -1;
  e->nb_enceintes = 1;
  strlcpy(e->manettes[0].nom, "Manette d'essai", sizeof e->manettes[0].nom);
  e->manettes[0].la = e->manettes[0].choisi = cle() && manette_;
  e->manettes[0].batterie = 80;
  e->nb_manettes = 1;
}
static bool sonne() {
  return cle() && enceinte_ && (le_son == Son::TENU || (dernier_son && esp_timer_get_time() - dernier_son < 3000000));
}
void regle_son(Son s) {
  lock_guard<mutex> l(m);
  debite();
  le_son = s;
  if (s == Son::COUPE) dernier_son = 0;
}
void regle_air(const Air &a) {
  lock_guard<mutex> l(m);
  debite();
  l_air = a;
}
void choisit(const Air &a) {
  le_choix = a;
  regle_air(a);
}
Air choix() { return le_choix; }
void regle_muet(Muet x) {
  lock_guard<mutex> l(m);
  debite();
  le_muet = x;
}
bool lien(Lien *l) {
  dors(60000);
  lock_guard<mutex> x(m);
  const int16_t force = !csr ? Lien::INCONNU : l_air.force ? l_air.force : 4;
  const bool la = cle() && enceinte_;
  *l = {la, force, force, (int16_t)(la && csr ? dbm_du_lien : (int)Lien::INCONNU), 255, 0, (int16_t)(l_air.ecart ? 57 : 79)};
  return true;
}
void rappelle() {
  thread([] {
    {
      lock_guard<mutex> l(m);
      if (!cle() || !enceinte_) return;
      enceinte_ = false;
    }
    dors(700000);
    lock_guard<mutex> l(m);
    enceinte_ = true;
    if (csr) dbm_du_lien = l_air.force ? l_air.force : 4;
  }).detach();
}
static atomic<int> demandes{0};
void associe() { demandes++; }
void enceinte(int) { demandes++; }
void oublie_enceinte(int) { demandes++; }
void oublie_manette(int) { demandes++; }

using namespace esphome::usb_bluetooth;
static HidReportMap descripteur;
static InputDevice la_manette;
void lance(bool coupe) {
  manettes::lance();
  if (coupe) {
    etat_cle = Cle::COUPEE;
    return;
  }
  static const uint8_t android[] = {
      0x05, 0x01, 0x09, 0x05, 0xa1, 0x01, 0x85, 0x01,
      0x09, 0x39, 0x15, 0x00, 0x25, 0x07, 0x75, 0x04, 0x95, 0x01, 0x81, 0x42,
      0x75, 0x04, 0x95, 0x01, 0x81, 0x03,
      0x09, 0x30, 0x09, 0x31, 0x09, 0x32, 0x09, 0x35, 0x15, 0x00, 0x26, 0xff, 0x00, 0x75, 0x08, 0x95, 0x04, 0x81, 0x02,
      0x05, 0x02, 0x09, 0xc5, 0x09, 0xc4, 0x95, 0x02, 0x81, 0x02,
      0x05, 0x09, 0x19, 0x01, 0x29, 0x0f, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x0f, 0x81, 0x02,
      0x95, 0x01, 0x81, 0x03,
      0x85, 0x02, 0x05, 0x0c, 0x0a, 0x23, 0x02, 0x0a, 0x24, 0x02, 0x95, 0x02, 0x81, 0x02, 0x95, 0x06, 0x81, 0x03,
      0xc0};
  if (!descripteur.parse(android, sizeof android)) FAUTE("descripteur");
  la_manette.used = la_manette.open = true;
  la_manette.vendor = 0x0955;
  la_manette.product = 0x7214;
  la_manette.map = &descripteur;
  thread([] {
    dors(800000);
    for (;; dors(250000)) manettes::presence(0, cle() && manette_, "Manette d'essai");
  }).detach();
}
// a b x y start home rien haut bas gauche droite
static void bouton(const string &quoi) {
  uint8_t r[10] = {1, 0x0f, 128, 128, 128, 128, 0, 0, 0, 0}, h[2] = {2, 0};
  static const map<string, int> bits = {{"a", 0}, {"b", 1}, {"x", 3}, {"y", 4}, {"start", 11}};
  static const map<string, int> sens = {{"haut", 0}, {"droite", 2}, {"bas", 4}, {"gauche", 6}};
  if (bits.count(quoi)) r[8 + bits.at(quoi) / 8] = (uint8_t)(1 << bits.at(quoi) % 8);
  else if (sens.count(quoi)) r[1] = (uint8_t)sens.at(quoi);
  else if (quoi == "home") h[1] = 1;
  else if (quoi != "rien") FAUTE("bouton %s", quoi.c_str());
  manettes::rapport(0, la_manette, r, sizeof r);
  manettes::rapport(0, la_manette, h, sizeof h);
}
}  // namespace bluetooth

// 34 Mbit/s without sound, 32 with it. A start's word says what is to blame: the dongle's radio, less so when it sends
// weaker or away from the Wi-Fi; the USB's work; or the whole of the program, whatever becomes of the sound.
static enum { PERSONNE, LA_RADIO, L_USB, LE_PROGRAMME } fautif;
static double mbits_radio() {
  using namespace bluetooth;
  lock_guard<mutex> l(m);
  if (!sonne()) return 34;
  switch (fautif) {
    case LA_RADIO: return le_muet != Muet::NON ? 34 : dbm_du_lien < -15 ? (l_air.ecart ? 31 : 30) : l_air.bitpool ? 26 : l_air.ecart ? 21 : 19;
    case L_USB: return le_muet == Muet::TOUT ? 33 : 19;
    case LE_PROGRAMME: return 19;
    default: return 32;
  }
}

// ── The diagnostic page ───────────────────────────────────────────────────
static mutex web_m;
static map<string, httpd_uri_t> pages_web;
esp_err_t httpd_start(httpd_handle_t *h, const httpd_config_t *) {
  *h = &pages_web;
  return ESP_OK;
}
esp_err_t httpd_register_uri_handler(httpd_handle_t, const httpd_uri_t *u) {
  lock_guard<mutex> l(web_m);
  pages_web[u->uri] = *u;
  return ESP_OK;
}
esp_err_t httpd_resp_set_type(httpd_req_t *, const char *) { return ESP_OK; }
esp_err_t httpd_resp_sendstr_chunk(httpd_req_t *r, const char *s) {
  if (s) ((string *)r->vers)->append(s);
  return ESP_OK;
}
esp_err_t httpd_resp_send(httpd_req_t *r, const char *s, ssize_t n) {
  ((string *)r->vers)->append(s, (size_t)n);
  return ESP_OK;
}
esp_err_t httpd_resp_send_500(httpd_req_t *) {
  FAUTE("page 500");
  return ESP_OK;
}
static string page_web(const string &uri) {
  httpd_uri_t u;
  {
    lock_guard<mutex> l(web_m);
    if (!pages_web.count(uri)) return "absente";
    u = pages_web[uri];
  }
  string s, une_ligne;
  httpd_req_t r{&s};
  u.handler(&r);
  for (const char c : s) une_ligne += c == '\n' ? string("\\n") : string(1, c);
  return une_ligne;
}

// ── What the player sees ──────────────────────────────────────────────────
static int borne(double v) { return v < 0 ? 0 : v > 255 ? 255 : (int)lround(v); }
static void photo(const string &nom) {
  vector<uint8_t> t(CARTE_OCTETS);
  bool yuv;
  {
    lock_guard<mutex> l(dalle_m);
    memcpy(t.data(), tampons[sur_la_dalle], CARTE_OCTETS);
    yuv = yuv_;
  }
  vector<uint8_t> o;
  o.reserve(CARTE_W * CARTE_H * 3);
  for (int k = CARTE_W * CARTE_H - 1; k >= 0; k--) {       // the panel hangs upside down
    if (yuv) {
      const uint8_t *p = &t[(size_t)(k & ~1) * 2];
      const double u = p[0] - 128, v = p[2] - 128, y = p[1 + 2 * (k & 1)];
      o.push_back((uint8_t)borne(y + 1.402 * v));
      o.push_back((uint8_t)borne(y - 0.344136 * u - 0.714136 * v));
      o.push_back((uint8_t)borne(y + 1.772 * u));
    } else {
      uint16_t v;
      memcpy(&v, &t[(size_t)k * 2], 2);
      o.push_back((uint8_t)((v >> 11) * 255 / 31));
      o.push_back((uint8_t)((v >> 5 & 63) * 255 / 63));
      o.push_back((uint8_t)((v & 31) * 255 / 31));
    }
  }
  FILE *f = fopen((DOSSIER + "/" + nom + ".ppm").c_str(), "wb");
  fprintf(f, "P6 %d %d 255\n", CARTE_W, CARTE_H);
  fwrite(o.data(), 1, o.size(), f);
  fclose(f);
}

// folder, then: essai (not kept yet), seul (no other launcher), sanscarte, plante (after a crash), bloquee (the
// dongle), csr (one that lets itself be told how strong to send), radio, usb, programme (what slows the Wi-Fi down), a
// number (the bench's port)
int main(int, char **v) {
  signal(SIGPIPE, SIG_IGN);
  DOSSIER = v[1];
  for (char **a = v + 2; *a; a++) {
    en_essai |= !strcmp(*a, "essai");
    seul |= !strcmp(*a, "seul");
    if (!strcmp(*a, "plante")) {
      plante = true;
      attendue = "three crashes in a row";
    }
    if (!strcmp(*a, "sanscarte")) carte_la = false;
    if (!strcmp(*a, "csr")) bluetooth::csr = true;
    if (!strcmp(*a, "radio")) fautif = LA_RADIO;
    if (!strcmp(*a, "usb")) fautif = L_USB;
    if (!strcmp(*a, "programme")) fautif = LE_PROGRAMME;
    if (atoi(*a)) port_du_banc = atoi(*a);
    if (!strcmp(*a, "bloquee")) bluetooth::met_cle(*a);
  }
  rtc(false);
  app_main();
  char ligne[256];
  while (fgets(ligne, sizeof ligne, stdin)) {
    ligne[strcspn(ligne, "\n")] = 0;
    char *reste = strchr(ligne, ' ');
    if (reste) *reste++ = 0;
    const string c = ligne, x = reste ? reste : "";
    if (c == "photo") {
      photo(x);
      printf("%s lumiere %d\n", yuv_ ? "YUV" : "RGB", lumiere.load());
    } else if (c == "doigts") {      // x y x y ...
      vector<carte_doigt_t> d;
      int a, b, n = 0;
      for (const char *p = x.c_str(); sscanf(p, "%d %d%n", &a, &b, &n) == 2; p += n)
        d.push_back({(uint8_t)d.size(), (int16_t)a, (int16_t)b});
      lock_guard<mutex> l(doigts_m);
      doigts = d;
      puts("ok");
    } else if (c == "bouton") {
      bluetooth::bouton(x);
      puts("ok");
    } else if (c == "wifi") {
      reseau::met(x == "1");
      puts("ok");
    } else if (c == "enceinte" || c == "manette") {
      lock_guard<mutex> l(bluetooth::m);
      (c == "manette" ? bluetooth::manette_ : bluetooth::enceinte_) = x == "1";
      puts("ok");
    } else if (c == "choix") {       // what is kept for the sound
      const auto a = bluetooth::choix();
      printf("%d %d %d %d\n", a.bitpool, a.mbit, a.ecart, a.force);
    } else if (c == "cle") {
      bluetooth::met_cle(x);
      puts("ok");
    } else if (c == "usuel") {       // nothing of the bench is left
      lock_guard<mutex> l(bluetooth::m);
      puts(bluetooth::le_son == bluetooth::Son::LIBRE && bluetooth::l_air == bluetooth::le_choix && bluetooth::le_muet == bluetooth::Muet::NON &&
           reseau::garde_ && reseau::dbm_ == 20 ? "oui" : "non");
    } else if (c == "port") {
      lock_guard<mutex> l(annonce_m);
      printf("%s\n", annonce.empty() ? "aucun" : annonce.c_str());
    } else if (c == "compte") {      // pictures on the glass, decoded, changes of format, blocks, queues, tasks
      printf("%d %d %d %d %d %d\n", montres.load(), jpegs.load(), formats.load(), blocs.load(), files.load(), fils.load());
    } else if (c == "son") {         // bytes, holes, bytes thrown away, highest, waiting, aimed at
      const bluetooth::Attente a = bluetooth::attente();
      lock_guard<mutex> l(bluetooth::m);
      printf("%llu %u %llu %d %u %u\n", (unsigned long long)bluetooth::recus, a.coupures - bluetooth::coupures_vues,
             (unsigned long long)bluetooth::jetes, bluetooth::plus_haut, a.la, a.voulu);
      bluetooth::coupures_vues = a.coupures;
      bluetooth::jetes = bluetooth::plus_haut = 0;
    } else if (c == "page") {
      printf("%s\n", page_web(x).c_str());
    } else if (c == "nom") {         // host, ms, address or -, port
      char h[64], ip[32];
      Nom n = {};
      unsigned port = 0;
      sscanf(x.c_str(), "%63s %d %31s %u", h, &n.ms, ip, &port);
      n.ip = *ip == '-' ? 0 : inet_addr(ip);
      faux_coeur(true);
      noms[h] = n;
      if (n.ip) portes[n.ip] = (uint16_t)port;
      faux_coeur(false);
      puts("ok");
    } else if (c == "debit") {       // where the speed test is
      Debit d;
      debit::etat(&d);
      printf("%d %d %d\n", d.phase, d.internet, d.son);
    } else if (c == "piles") {
      lock_guard<mutex> l(piles_m);
      for (const auto &v : vivantes) mesure_pile(v.first, *v.second);
      for (const auto &m : piles) printf("%s:%zu/%u ", m.first.c_str(), m.second.second, m.second.first);
      puts("");
    } else if (c == "fautes") {
      printf("%d\n", fautes.load());
    } else {
      puts("quoi ?");
    }
    fflush(stdout);
  }
  rtc(true);
  _exit(fautes ? 1 : 0);
}
