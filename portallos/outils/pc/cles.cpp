// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The Bluetooth engine on a PC: components/usb_bluetooth unchanged, between dongles that exist only here and a Bluedroid
// that is only its start, its credits and its asserts (ESP-IDF v5.5.6: controller.c, hci_layer.c, hci_packet_parser.c,
// l2c_utils.c). cles.py builds it and runs every scenario: cles <folder> <scenario> [step].
#include <unistd.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <functional>
#include <list>
#include <map>
#include <memory>
#include <mutex>
#include <random>
#include <set>
#include <string>
#include <thread>
#include <vector>
#include "bluetooth.h"
#include "cles.h"
#include "hci_ledger.h"
#include "reseau.h"
#include "serial_dongle.h"
#include "usb_bluetooth.h"

using namespace std;
using namespace esphome::usb_bluetooth;
using Octets = vector<uint8_t>;
using Etat = UsbBluetooth::DongleState;

static string dossier;
static int faits, rates;
#define VERIFIE(x, ...) \
  do { \
    faits++; \
    if (!(x)) { \
      rates++; \
      printf("  RATE ligne %d : %s", __LINE__, #x); \
      printf(" ; " __VA_ARGS__); \
      printf("\n"); \
      fflush(stdout); \
    } \
  } while (0)

static double temps() {              // ms
  static const auto debut = chrono::steady_clock::now();
  return chrono::duration<double, milli>(chrono::steady_clock::now() - debut).count();
}
static void dors(double ms) { this_thread::sleep_for(chrono::duration<double, milli>(ms)); }

// ── ESP-IDF ───────────────────────────────────────────────────────────────
#if __GLIBC__ == 2 && __GLIBC_MINOR__ < 38
size_t strlcpy(char *d, const char *s, size_t n) {
  const size_t l = strlen(s);
  if (n) {
    const size_t k = l < n - 1 ? l : n - 1;
    memcpy(d, s, k);
    d[k] = 0;
  }
  return l;
}
#endif
void faux_log(char niveau, const char *tag, const char *fmt, ...) {
  char s[600];
  va_list a;
  va_start(a, fmt);
  vsnprintf(s, sizeof s, fmt, a);
  va_end(a);
  fprintf(stderr, "%c (%.0f) %s: %s\n", niveau, temps(), tag, s);
}
struct FauxTache {
  mutex m;
  condition_variable cv;
  uint32_t avis = 0;
};
struct FauxQueue {
  size_t n, taille;
  mutex m;
  condition_variable cv;
  deque<Octets> d;
};
struct Fin {};
static thread_local FauxTache *moi = nullptr;
static atomic<int> taches{0};
static bool attend_cv(condition_variable &cv, unique_lock<mutex> &l, TickType_t t, const function<bool()> &f) {
  if (t == portMAX_DELAY) {
    cv.wait(l, f);
    return true;
  }
  return cv.wait_for(l, chrono::milliseconds(t), f);
}
QueueHandle_t xQueueCreate(unsigned n, unsigned taille) {
  auto *q = new FauxQueue;
  q->n = n;
  q->taille = taille;
  return q;
}
BaseType_t xQueueSend(QueueHandle_t q, const void *x, TickType_t t) {
  unique_lock<mutex> l(q->m);
  if (!attend_cv(q->cv, l, t, [&] { return q->d.size() < q->n; })) return pdFALSE;
  q->d.emplace_back((const uint8_t *)x, (const uint8_t *)x + q->taille);
  q->cv.notify_all();
  return pdTRUE;
}
BaseType_t xQueueReceive(QueueHandle_t q, void *x, TickType_t t) {
  unique_lock<mutex> l(q->m);
  if (!attend_cv(q->cv, l, t, [&] { return !q->d.empty(); })) return pdFALSE;
  if (q->taille) memcpy(x, q->d.front().data(), q->taille);
  q->d.pop_front();
  q->cv.notify_all();
  return pdTRUE;
}
SemaphoreHandle_t xSemaphoreCreateMutex() {
  QueueHandle_t q = xQueueCreate(1, 0);
  xQueueSend(q, "", 0);
  return q;
}
SemaphoreHandle_t xSemaphoreCreateBinary() { return xQueueCreate(1, 0); }
BaseType_t xSemaphoreTake(SemaphoreHandle_t s, TickType_t t) { return xQueueReceive(s, nullptr, t); }
BaseType_t xSemaphoreGive(SemaphoreHandle_t s) { return xQueueSend(s, "", 0); }
BaseType_t xTaskCreate(void (*f)(void *), const char *, uint32_t, void *x, UBaseType_t, TaskHandle_t *h) {
  auto *t = new FauxTache;           // never freed, like a handle somebody may still hold
  if (h) *h = t;
  taches++;
  thread([=] {
    moi = t;
    try {
      f(x);
    } catch (Fin) {
    }
    taches--;
  }).detach();
  return pdPASS;
}
void vTaskDelete(TaskHandle_t) { throw Fin{}; }
void vTaskDelay(TickType_t t) { dors(t ? t : 0.05); }
TickType_t xTaskGetTickCount() { return (TickType_t)temps() + 1000; }
int64_t esp_timer_get_time() { return (int64_t)(temps() * 1000) + 1000000; }
TaskHandle_t xTaskGetCurrentTaskHandle() { return moi; }
uint32_t ulTaskNotifyTake(BaseType_t, TickType_t t) {
  unique_lock<mutex> l(moi->m);
  attend_cv(moi->cv, l, t, [] { return moi->avis != 0; });
  const uint32_t n = moi->avis;
  moi->avis = 0;
  return n;
}
void vTaskNotifyGiveFromISR(TaskHandle_t h, BaseType_t *) {
  if (!h) abort();
  lock_guard<mutex> l(h->m);
  h->avis++;
  h->cv.notify_all();
}
static recursive_mutex critique;
void taskENTER_CRITICAL(portMUX_TYPE *) { critique.lock(); }
void taskEXIT_CRITICAL(portMUX_TYPE *) { critique.unlock(); }
void *heap_caps_aligned_alloc(size_t a, size_t n, unsigned) { return aligned_alloc(a, (n + a - 1) / a * a); }
void *heap_caps_malloc(size_t n, unsigned) { return malloc(n); }
void heap_caps_free(void *p) { free(p); }
static uint32_t hasard() {
  static mutex m;
  static mt19937 g(getpid());
  lock_guard<mutex> l(m);
  return g();
}
uint32_t esp_random() { return hasard(); }

static struct {
  mutex m;
  map<string, map<string, Octets>> d;
  vector<string> ouverts;
} nvs;
static string nvs_fichier() { return dossier + "/nvs.txt"; }
static void nvs_lit() {
  if (FILE *f = fopen(nvs_fichier().c_str(), "r")) {
    char e[32], k[32], h[4096];
    while (fscanf(f, "%31s %31s %4095s", e, k, h) == 3) {
      Octets o;
      for (const char *p = h + 1; p[0] && p[1]; p += 2) {
        unsigned v;
        sscanf(p, "%2x", &v);
        o.push_back((uint8_t)v);
      }
      nvs.d[e][k] = o;
    }
    fclose(f);
  }
}
esp_err_t nvs_open(const char *espace, int mode, nvs_handle_t *h) {
  lock_guard<mutex> l(nvs.m);
  if (strlen(espace) > 15 || (mode == NVS_READONLY && !nvs.d.count(espace))) return ESP_FAIL;
  nvs.d[espace];
  nvs.ouverts.push_back(espace);
  *h = (int)nvs.ouverts.size() - 1;
  return ESP_OK;
}
void nvs_close(nvs_handle_t) {}
esp_err_t nvs_get_blob(nvs_handle_t h, const char *nom, void *v, size_t *n) {
  lock_guard<mutex> l(nvs.m);
  auto &e = nvs.d[nvs.ouverts[(size_t)h]];
  if (!e.count(nom)) return ESP_FAIL;
  const Octets &o = e[nom];
  if (v && *n < o.size()) return ESP_FAIL;
  *n = o.size();
  if (v) memcpy(v, o.data(), o.size());
  return ESP_OK;
}
esp_err_t nvs_set_blob(nvs_handle_t h, const char *nom, const void *v, size_t n) {
  if (strlen(nom) > 15) return ESP_FAIL;
  lock_guard<mutex> l(nvs.m);
  nvs.d[nvs.ouverts[(size_t)h]][nom] = Octets((const uint8_t *)v, (const uint8_t *)v + n);
  return ESP_OK;
}
esp_err_t nvs_commit(nvs_handle_t) {
  lock_guard<mutex> l(nvs.m);
  FILE *f = fopen(nvs_fichier().c_str(), "w");
  for (const auto &e : nvs.d)
    for (const auto &k : e.second) {
      fprintf(f, "%s %s x", e.first.c_str(), k.first.c_str());
      for (uint8_t b : k.second) fprintf(f, "%02x", b);
      fprintf(f, "\n");
    }
  fclose(f);
  return ESP_OK;
}

// ── A Bluetooth controller, whatever carries its packets ──────────────────
struct Radio {
  uint8_t lmp;
  uint16_t fabricant;
  const char *nom;
  array<uint8_t, 6> adresse;
  uint8_t traits[3][8];
  uint8_t derniere;                  // page of features
  uint16_t acl_l;
  uint8_t acl_n, le_n;
  enum { COURT, ETAT } refus;        // of a command it does not know: four bytes, or a Command Status
  set<uint16_t> inconnues, muettes;
};
static const Radio TPLINK = {10, 15, "Une radio 5.1", {0x9C, 0x53, 0x22, 0x10, 0x20, 0x30},
  {{0xFF, 0xFF, 0xFF, 0xFE, 0xDB, 0xFD, 0x7B, 0x87}, {}, {0x3F, 0x0B, 0, 0, 0, 0, 0, 0}}, 2, 1021, 6, 8, Radio::COURT, {}, {}};
static const Radio CSR = {3, 10, "", {0x00, 0x15, 0x83, 0x0C, 0xBF, 0xEB},
  {{0xFF, 0xFF, 0x8F, 0xFE, 0x9B, 0xF9, 0x00, 0x80}, {}, {}}, 0, 384, 8, 0, Radio::COURT, {}, {}};
static const Radio COPIE = {6, 10, "CSR8510 A10", {0x00, 0x1A, 0x7D, 0xDA, 0x71, 0x13},
  {{0xFF, 0xFF, 0x8F, 0xFE, 0xDB, 0xFF, 0x5B, 0x87}, {}, {}}, 0, 310, 10, 0, Radio::COURT, {}, {}};
static const Radio ESP32 = {8, 96, "ESP32", {0x24, 0x0A, 0xC4, 0x01, 0x02, 0x03},
  {{0xBF, 0xEE, 0xCD, 0xFE, 0xDB, 0xFF, 0x7B, 0x87}, {}, {0x01, 0x03, 0, 0, 0, 0, 0, 0}}, 2, 1021, 9, 10, Radio::COURT, {}, {}};

[[noreturn]] static void tombe(const char *quoi);
struct Controleur {
  Radio r;
  function<void(const Octets &)> evt, acl;
  vector<uint16_t> vues;             // every command it was given
  map<uint16_t, Octets> regles;      // and the latest parameters
  vector<Octets> dits;               // every event it gave
  deque<pair<double, Octets>> tard;
  bool ssp = false, le = false;
  int8_t depart = 4, maxi = 4, lien = 4;                          // dBm: a CSR's own, and what the last link started at
  size_t emis = 0;                                                // bytes for the radio

  explicit Controleur(const Radio &quoi) : r(quoi) {}
  void dit(const Octets &e) {
    dits.push_back(e);
    evt(e);
  }
  void complet(uint16_t op, uint8_t etat, const Octets &reste = {}) {
    Octets e = {0x0E, (uint8_t)(4 + reste.size()), 1, (uint8_t)op, (uint8_t)(op >> 8), etat};
    e.insert(e.end(), reste.begin(), reste.end());
    dit(e);
  }
  void statut(uint16_t op, uint8_t etat) { dit({0x0F, 4, etat, 1, (uint8_t)op, (uint8_t)(op >> 8)}); }
  void remet() {
    ssp = le = false;
    tard.clear();
  }
  bool a_le() const { return r.traits[0][4] & 0x40; }
  void passe() {
    while (!tard.empty() && temps() >= tard.front().first) {
      const Octets e = tard.front().second;
      tard.pop_front();
      dit(e);
    }
  }
  static bool par_statut(uint16_t op) {
    static const set<uint16_t> completes = {0x0402, 0x0404, 0x0408, 0x040B, 0x040C, 0x040D, 0x040E, 0x041A, 0x042B, 0x042C, 0x042D,
                                            0x042E, 0x042F, 0x0430, 0x0433, 0x0434};
    return op >> 10 == 1 && !completes.count(op);
  }
  void commande(const uint8_t *c, size_t n) {
    const uint16_t op = (uint16_t)(c[0] | c[1] << 8);
    vues.push_back(op);
    regles[op] = Octets(c + 3, c + n);
    if (r.muettes.count(op)) return;
    const bool sait_ssp = r.traits[0][6] & 8;
    if (r.inconnues.count(op) || ((op >> 10 == 8 || op == 0x0C6D) && !a_le()) ||
        ((op == 0x0C56 || op == 0x0C7A || op == 0x0C52) && !sait_ssp)) {
      if (r.refus == Radio::ETAT) statut(op, 1);
      else complet(op, 1);
      return;
    }
    Octets x;
    switch (op) {
      case 0xFC00: {                                              // CSR's own: an event of its own, and nothing else
        x.assign(c, c + n);
        x[0] = 0xFF;
        x.erase(x.begin() + 1, x.begin() + 2);                    // code, length, C2, type, words, sequence, variable, status, value
        if (n != 22 || x[1] != 19 || x[2] != 0xC2 || (x[3] | x[4]) & ~2 || x[5] != 9) tombe("une question mal faite à la CSR");
        const uint16_t quoi = (uint16_t)(x[9] | x[10] << 8);
        int8_t *v = quoi == 0x6827 ? &maxi : quoi == 0x682B ? &depart : nullptr;
        if (v && x[3] == 2) *v = (int8_t)x[13];
        if (depart > maxi) tombe("une liaison partirait plus fort que le maximum");
        x[3] = 1;
        if (!v) x[11] = 4;
        else x[13] = (uint8_t)*v, x[14] = *v < 0 ? 0xFF : 0;
        return dit(x);
      }
      case 0x0C2D: return complet(op, 0, {c[3], c[4], (uint8_t)(c[5] ? maxi : lien)});
      case 0x1403: return complet(op, 0, {c[3], c[4], 200});
      case 0x1405: return complet(op, 0, {c[3], c[4], (uint8_t)-3});
      case 0x1406: return complet(op, 0, {c[3], c[4], 1, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 7, 0, 0});
      case 0x0C03: remet(); return complet(op, 0);
      case 0x0C14:
        x.assign(r.nom, r.nom + strlen(r.nom));
        x.resize(248);
        return complet(op, 0, x);
      case 0x1001: return complet(op, 0, {r.lmp, 1, 0, r.lmp, (uint8_t)r.fabricant, (uint8_t)(r.fabricant >> 8), 2, 0});
      case 0x1002: return complet(op, 0, Octets(64, 0xFF));
      case 0x1003: return complet(op, 0, Octets(r.traits[0], r.traits[0] + 8));
      case 0x1004: {
        const uint8_t p = c[3];
        x = {p, r.derniere};
        if (p > r.derniere) {
          x.resize(10);
          return complet(op, 0x12, x);
        }
        x.insert(x.end(), r.traits[p], r.traits[p] + 8);
        if (p == 1) x[2] = (uint8_t)(ssp | le << 1);
        return complet(op, 0, x);
      }
      case 0x1005: return complet(op, 0, {(uint8_t)r.acl_l, (uint8_t)(r.acl_l >> 8), 64, r.acl_n, 0, 8, 0});
      case 0x1009: return complet(op, 0, Octets(r.adresse.rbegin(), r.adresse.rend()));
      case 0x0C56: ssp = c[3]; return complet(op, 0);
      case 0x0C6D: le = c[3]; return complet(op, 0);
      case 0x0C01: return complet(op, r.lmp < 4 ? 0x12 : 0);      // what the real one was seen to say
      case 0x2002: return complet(op, 0, {(uint8_t)(r.le_n ? 251 : 0), 0, r.le_n});
      case 0x2003: return complet(op, 0, {0x21, 0, 0, 0, 0, 0, 0, 0});
      case 0x200F: return complet(op, 0, {12});
      case 0x201C: return complet(op, 0, Octets(8, 0xFF));
      case 0x2023: return complet(op, 0, {27, 0, 0x48, 1});
      case 0x202A: return complet(op, 0, {5});
      case 0x0405: {
        lien = depart;
        statut(op, 0);
        Octets e = {3, 11, 0, 0x42, 0};
        e.insert(e.end(), c + 3, c + 9);
        e.insert(e.end(), {1, 0});
        tard.push_back({temps() + 40, e});
        return;
      }
      default:
        if (par_statut(op)) statut(op, 0);
        else complet(op, 0);
    }
  }
  void donnees(const uint8_t *d, size_t n) {                      // back where it comes from
    emis += n;
    dit({0x13, 5, 1, d[0], (uint8_t)(d[1] & 0x0F), 1, 0});
    Octets e(d, d + n);
    e[1] = (uint8_t)((e[1] & 0x0F) | 0x20);
    acl(e);
  }
};

// ── What is in the socket ─────────────────────────────────────────────────
struct Peripherique {
  uint16_t vid = 0, pid = 0;
  map<uint8_t, uint8_t> bascule;     // DATA0 or DATA1, for every endpoint
  virtual ~Peripherique() = default;
  virtual void decrit(usbh_configuration *c) = 0;
  virtual void allume() = 0;
  virtual int controle(const usb_setup_packet &s, const uint8_t *d) = 0;
  virtual int entre(uint8_t ep, uint8_t *d, unsigned place) = 0;  // one packet; -1: nothing now
  virtual bool sort(uint8_t ep, const uint8_t *d, unsigned n) = 0;
};

struct CleUsb : Peripherique {
  Controleur c;
  deque<Octets> evts, acls;          // packets
  Octets monte;
  CleUsb(const Radio &r, uint16_t v, uint16_t p) : c(r) {
    vid = v;
    pid = p;
    c.evt = [this](const Octets &e) { coupe(evts, e, 16); };
    c.acl = [this](const Octets &e) { coupe(acls, e, 64); };
  }
  static void coupe(deque<Octets> &q, const Octets &e, size_t mps) {      // and no empty packet behind a full one
    for (size_t i = 0; i < e.size(); i += mps) q.emplace_back(e.begin() + (long)i, e.begin() + (long)min(i + mps, e.size()));
  }
  void decrit(usbh_configuration *k) override {
    k->config_desc.bNumInterfaces = 2;
    k->intf[0].altsetting[0] = {{0, 3, 0xE0, 1, 1}, {{{0x81, 3, 16, 1}}, {{0x02, 2, 64, 0}}, {{0x82, 2, 64, 0}}}};
    k->intf[1].altsetting[0] = {{1, 0, 0xE0, 1, 1}, {}};
  }
  void allume() override {
    evts.clear();
    acls.clear();
    monte.clear();
    c.remet();
    c.depart = c.maxi = 4;
  }
  int controle(const usb_setup_packet &s, const uint8_t *d) override {
    if (s.bmRequestType != 0x20 || s.bRequest) return -USB_ERR_STALL;
    c.commande(d, s.wLength);
    return s.wLength;
  }
  int entre(uint8_t ep, uint8_t *d, unsigned place) override {
    c.passe();
    deque<Octets> &q = ep == 0x81 ? evts : acls;
    if (q.empty()) return -1;
    const Octets p = q.front();
    q.pop_front();
    if (p.size() > place) abort();
    memcpy(d, p.data(), p.size());
    return (int)p.size();
  }
  bool sort(uint8_t, const uint8_t *d, unsigned n) override {
    monte.insert(monte.end(), d, d + n);
    while (monte.size() >= 4) {
      const size_t l = 4u + (monte[2] | monte[3] << 8);
      if (monte.size() < l) break;
      c.donnees(monte.data(), l);
      monte.erase(monte.begin(), monte.begin() + (long)l);
    }
    return true;
  }
};

// An Atom Lite: FTDI's chip, or one that says it is, and an ESP32 behind it at 75 bytes a millisecond.
struct CleSerie : Peripherique {
  enum Programme { DONGLE, ANCIEN, BAVARD, MUET } programme;
  Controleur c;
  double perd = 0, change = 0;       // of a byte on its way to the PC
  uint32_t trous = 0;
  // The chip.
  uint8_t latence = 16;
  uint16_t vitesse = 0, format = 0xFFFF;
  bool reset = false;
  deque<uint8_t> puce, vers_esp;
  double parti = 0, coule = 0;
  uint32_t resets = 0;
  // The ESP32.
  double debout = 1e18, bat = 0, paquet = 0, recu = 0;
  int coups = 0;
  bool vit = false;
  deque<uint8_t> file;               // to its UART
  Octets monte;
  uint8_t epoque = 0;
  uint16_t suivant = 0;
  deque<pair<uint16_t, Octets>> gardes;

  CleSerie(Programme p, const Radio &r = ESP32) : programme(p), c(r) {
    vid = 0x0403;
    pid = 0x6001;
    c.evt = [this](const Octets &e) { envoie(4, e); };
    c.acl = [this](const Octets &e) { envoie(2, e); };
  }
  static uint16_t crc(uint16_t v, const Octets &o) {
    for (uint8_t b : o)
      for (int i = (v ^= (uint16_t)(b << 8), 0); i < 8; i++) v = (uint16_t)(v & 0x8000 ? v << 1 ^ 0x1021 : v << 1);
    return v;
  }
  void ecrit(const Octets &o) { file.insert(file.end(), o.begin(), o.end()); }
  void scelle(Octets o, uint8_t e, bool ecrit_le = true) {
    const uint16_t v = crc((uint16_t)(0xFFFF ^ (e << 8 | e)), o);
    o.push_back((uint8_t)v);
    o.push_back((uint8_t)(v >> 8));
    if (o[0] == 0xC5) gardes.push_back({suivant++, o});
    if (gardes.size() > 127) gardes.pop_front();
    if (ecrit_le) ecrit(o);
  }
  void envoie(uint8_t genre, const Octets &e) {
    Octets h4 = {genre};
    h4.insert(h4.end(), e.begin(), e.end());
    if (!epoque) return ecrit(h4);
    Octets o = {0xC5, (uint8_t)suivant, (uint8_t)h4.size(), (uint8_t)(h4.size() >> 8)};
    o.push_back((uint8_t)(o[1] ^ o[2] ^ o[3] ^ epoque ^ 0x5A));
    o.insert(o.end(), h4.begin(), h4.end());
    scelle(o, epoque);
    paquet = temps();
    coups = 0;
  }
  void demarre(uint8_t raison) {
    vit = false;
    epoque = 0;
    suivant = 0;
    gardes.clear();
    monte.clear();
    file.clear();
    c.remet();
    debout = temps() + 300;
    raison_ = raison;
    if (programme != MUET)
      for (int i = 0; i < 60; i++) file.push_back((uint8_t)hasard());     // the ROM's banner, at another rate
  }
  uint8_t raison_ = 1;
  void allume() override {
    latence = 16;
    vitesse = 0;
    format = 0xFFFF;
    reset = false;
    puce.clear();
    vers_esp.clear();
    parti = coule = temps();
    demarre(1);
  }
  void decrit(usbh_configuration *k) override {
    k->config_desc.bNumInterfaces = 1;
    k->intf[0].altsetting[0] = {{0, 2, 0xFF, 0xFF, 0xFF}, {{{0x81, 2, 64, 0}}, {{0x02, 2, 64, 0}}}};
  }
  int controle(const usb_setup_packet &s, const uint8_t *) override {
    if (s.bmRequestType != 0x40 || s.wLength) return -USB_ERR_STALL;
    switch (s.bRequest) {
      case 1:
        if (s.wValue & 0x200) {
          const bool r = s.wValue & 2;
          if (reset && !r) demarre(1), resets++;
          if (!reset && r) vit = false, file.clear(), debout = 1e18;
          reset = r;
        }
        break;
      case 2: break;
      case 3: vitesse = s.wValue; break;
      case 4: format = s.wValue; break;
      case 9: latence = (uint8_t)s.wValue; break;
      default: return -USB_ERR_STALL;
    }
    return 0;
  }
  void passe() {
    const double t = temps();
    if (!vit && t >= debout) {
      vit = true;
      debout = 1e18;
      if (programme == DONGLE)
        for (int i = 0; i < 2; i++) scelle({0xC7, raison_, 0}, 0);
      if (programme == BAVARD) ecrit(Octets(80, 'x'));
    }
    if (vit) {
      c.passe();
      const double depuis = t - bat;
      if (epoque && !(depuis < 200 && (depuis < 10 || coups >= 3 || t - paquet < 8))) {
        scelle({0xC6, (uint8_t)suivant, (uint8_t)(suivant >> 8)}, epoque);
        bat = t;
        coups++;
      }
    }
    // What a UART carries meanwhile, each way.
    size_t n = (size_t)((t - coule) * 75);
    if (!n) return;
    coule = t;
    if (n > 4000) n = 4000;
    const bool accord = vitesse == 4 && format == 8;
    for (size_t i = 0; i < n && !vers_esp.empty(); i++) {
      if (vit && accord) recoit(vers_esp.front());
      vers_esp.pop_front();
    }
    for (size_t i = 0; i < n && !file.empty(); i++) {
      uint8_t b = accord ? file.front() : (uint8_t)hasard();
      file.pop_front();
      const double h = hasard() / 4294967296.;
      if (h < perd) {
        trous++;
        continue;
      }
      if (h < perd + change) {
        trous++;
        b ^= (uint8_t)(1 << hasard() % 8);
      }
      puce.push_back(b);
    }
  }
  int entre(uint8_t, uint8_t *d, unsigned) override {
    passe();
    const double t = temps();
    if (puce.size() < 62 && t - parti < latence) return -1;
    parti = t;
    d[0] = 0x01;
    d[1] = 0x60;
    unsigned n = 2;
    for (; n < 64 && !puce.empty(); n++, puce.pop_front()) d[n] = puce.front();
    return (int)n;
  }
  bool sort(uint8_t, const uint8_t *d, unsigned n) override {
    passe();
    if (vers_esp.size() + n > 128) return false;
    vers_esp.insert(vers_esp.end(), d, d + n);
    return true;
  }
  void recoit(uint8_t b) {
    const double t = temps();
    if (!monte.empty() && t - recu > 50) monte.clear();
    recu = t;
    if (monte.empty() && b != 1 && b != 2) return;
    monte.push_back(b);
    const size_t tete = monte[0] == 1 ? 4 : 5;
    if (monte.size() < tete) return;
    const size_t l = tete + (monte[0] == 1 ? monte[3] : monte[3] | monte[4] << 8);
    if (monte.size() < l) return;
    const Octets p = monte;
    monte.clear();
    if (programme == MUET || programme == BAVARD) return;
    if (p[0] == 2) return c.donnees(p.data() + 1, p.size() - 1);
    const uint16_t op = (uint16_t)(p[1] | p[2] << 8);
    if (op == 0xFC7E) {
      Octets r = {0x0E, 19, 1, 0x7E, 0xFC, 0, 'L', 'X', 'B', 'T', 2, 2, 0, 0, 0xB0, 0x71, 0x0B, 0, 0x0B, 7, 4};
      if (programme == ANCIEN) r[10] = r[11] = 1, r[18] = 3;
      return envoie(4, r);
    }
    if (op == 0xFC7A && programme == DONGLE) {
      epoque = p[4];
      suivant = 0;
      gardes.clear();
      return envoie(4, {0x0E, 4, 1, 0x7A, 0xFC, 0});
    }
    if (op == 0xFC79 && programme == DONGLE) {
      const uint8_t n = (uint8_t)(suivant - p[4]);
      if (n && n < 128)
        for (const auto &g : gardes)
          if ((uint16_t)(suivant - g.first) <= n) ecrit(g.second);
      return;
    }
    c.commande(p.data() + 1, p.size() - 1);
  }
};

// ── CherryUSB: one socket ─────────────────────────────────────────────────
static struct {
  mutex m;                           // the bus
  usbh_hubport port;
  usb_setup_packet setup;
  Peripherique *la = nullptr;
  uint32_t branchement = 0;
  list<usbh_urb *> seuls;            // those that end in an interrupt
  usbh_event_handler_t dit = nullptr;
  mutex ep0;
  uint32_t mauvaise_bascule = 0;
} usb;

// With the bus. True: it is over, and errorcode says how.
static bool avance(usbh_urb *u) {
  if (!usb.la) return false;                                 // it waits for its timeout
  if (u->branchement != usb.branchement) {
    u->errorcode = -USB_ERR_IO;                              // nobody has this address any more
    return true;
  }
  const uint8_t ep = u->ep->bEndpointAddress;
  const unsigned mps = USB_GET_MAXPACKETSIZE(u->ep->wMaxPacketSize);
  uint8_t &b = usb.la->bascule[ep];
  for (;;) {
    const bool accord = u->data_toggle == b;
    if (ep & 0x80) {
      uint8_t p[64];
      const int n = usb.la->entre(ep, p, mps);
      if (n < 0) return false;
      b ^= 1;
      if (!accord) {                                         // taken for one that came before
        usb.mauvaise_bascule++;
        continue;
      }
      u->data_toggle ^= 1;
      if (u->actual_length + (unsigned)n > u->transfer_buffer_length) {
        u->errorcode = -USB_ERR_BABBLE;
        return true;
      }
      memcpy(u->transfer_buffer + u->actual_length, p, (size_t)n);
      u->actual_length += (unsigned)n;
      if ((unsigned)n == mps && u->actual_length < u->transfer_buffer_length) continue;
    } else {
      unsigned n = u->transfer_buffer_length - u->actual_length;
      if (n > mps) n = mps;
      if (!accord) usb.mauvaise_bascule++;
      else if (!usb.la->sort(ep, u->transfer_buffer + u->actual_length, n)) return false;
      b ^= 1;
      u->data_toggle ^= 1;
      u->actual_length += n;
      if (u->actual_length < u->transfer_buffer_length) continue;
    }
    u->errorcode = 0;
    return true;
  }
}
int usbh_submit_urb(usbh_urb *u) {
  if (((uintptr_t)u->transfer_buffer & 63) != 0) abort();    // the cache's lines
  unique_lock<mutex> l(usb.m);
  if (!u->hport->connected) return -USB_ERR_NOTCONN;
  if (u->errorcode == -USB_ERR_BUSY) return -USB_ERR_BUSY;
  u->errorcode = -USB_ERR_BUSY;
  u->actual_length = 0;
  u->branchement = usb.branchement;
  if (!u->timeout) {
    usb.seuls.push_back(u);
    return 0;
  }
  const double fin = temps() + u->timeout;
  while (!avance(u)) {
    if (temps() >= fin) {
      u->errorcode = -USB_ERR_TIMEOUT;
      break;
    }
    l.unlock();
    dors(0.2);
    l.lock();
  }
  return u->errorcode;
}
int usbh_kill_urb(usbh_urb *u) {
  lock_guard<mutex> l(usb.m);
  for (auto i = usb.seuls.begin(); i != usb.seuls.end(); ++i)
    if (*i == u) {
      usb.seuls.erase(i);
      u->errorcode = -USB_ERR_SHUTDOWN;
      if (u->complete) u->complete(u->arg, -USB_ERR_SHUTDOWN);
      return 0;
    }
  return -USB_ERR_INVAL;
}
static void interruptions() {
  for (;; dors(0.1)) {
    vector<usbh_urb *> finis;
    {
      lock_guard<mutex> l(usb.m);
      for (auto i = usb.seuls.begin(); i != usb.seuls.end();)
        if (avance(*i)) {
          finis.push_back(*i);
          i = usb.seuls.erase(i);
        } else {
          ++i;
        }
    }
    for (usbh_urb *u : finis) u->complete(u->arg, u->errorcode < 0 ? u->errorcode : (int)u->actual_length);
  }
}
int usbh_control_transfer(usbh_hubport *h, usb_setup_packet *s, uint8_t *d) {
  if (!h->connected) return -USB_ERR_NODEV;
  lock_guard<mutex> e(usb.ep0);
  const usb_setup_packet la = *s;
  dors(0.3);
  lock_guard<mutex> l(usb.m);
  if (memcmp(&la, s, sizeof la)) {
    printf("  RATE : deux tâches remplissent la même demande\n");
    rates++;
  }
  return !h->connected || !usb.la ? -USB_ERR_NOTCONN : usb.la->controle(la, d);
}
int usbh_set_interface(usbh_hubport *h, uint8_t, uint8_t) {
  lock_guard<mutex> l(usb.m);
  if (!h->connected || !usb.la) return -USB_ERR_NOTCONN;
  usb.la->bascule.clear();
  return 0;
}
usbh_hubport *usbh_find_hubport(uint8_t, uint8_t hub, uint8_t port) {
  return hub == 1 && port == 1 && usb.port.connected ? &usb.port : nullptr;
}
int usbh_initialize(uint8_t, uintptr_t, usbh_event_handler_t f) {
  usb.dit = f;
  usb.port.setup = &usb.setup;
  thread(interruptions).detach();
  return 0;
}
static void branche(Peripherique *p, double enumere = 250) {
  {
    lock_guard<mutex> l(usb.m);
    usb.la = p;
    usb.branchement++;
    p->bascule.clear();
    p->allume();
    usb.port.port = usb.port.dev_addr = 1;
    usb.port.speed = USB_SPEED_FULL;
    usb.port.device_desc = {0, 0, 0, p->vid, p->pid};
    memset(&usb.port.config, 0, sizeof usb.port.config);
    p->decrit(&usb.port.config);
    usb.port.connected = true;
  }
  usb.dit(0, 1, 1, 0xFF, USBH_EVENT_DEVICE_CONNECTED);
  dors(enumere);
  usb.dit(0, 1, 1, 0xFF, USBH_EVENT_DEVICE_CONFIGURED);
}
static void debranche() {
  {
    lock_guard<mutex> l(usb.m);
    usb.la = nullptr;
    usb.port.connected = false;
  }
  usb.dit(0, 1, 1, 0, USBH_EVENT_INTERFACE_STOP);
  usb.dit(0, 1, 1, 0xFF, USBH_EVENT_DEVICE_DISCONNECTED);
}
template<typename F> static auto avec_bus(F f) {
  lock_guard<mutex> l(usb.m);
  return f();
}

// ── Bluedroid ─────────────────────────────────────────────────────────────
[[noreturn]] static void tombe(const char *quoi) {
  printf("  PANIQUE : %s\n", quoi);
  fflush(stdout);
  _exit(3);
}
static struct Bluedroid {
  struct Attente {
    uint16_t op;
    bool fini = false, futur;
    Octets rep;
  };
  mutex m;
  condition_variable cv;
  const esp_bluedroid_hci_driver_operations_t *ops = nullptr;
  int credits = 1;
  deque<Octets> commandes, donnees, recus;
  list<shared_ptr<Attente>> parties, prevues;
  vector<Octets> bruts;              // every event, as it was given
  int demarrages = 0, orphelines = 0;
  bool leve = false, ble = false;
  string cles = "bt_config.conf";
  uint8_t adresse[6] = {};
  int acl_n = 0, le_n = 0, acl_libres = 0;
  uint16_t acl_l = 0;
  bool lie = false;
  int fermes = 0;
  vector<Octets> acls;

  static int recoit(uint8_t *d, uint16_t n);
  static void place();

  void tache() {
    unique_lock<mutex> l(m);
    for (;;) {
      cv.wait_for(l, chrono::milliseconds(50));
      for (bool encore = true; encore;) {
        encore = false;
        if (!recus.empty()) {
          const Octets e = recus.front();
          recus.pop_front();
          lit(e);
          encore = true;
          continue;
        }
        if (!commandes.empty() && credits > 0 && ops->check_send_available()) {
          Octets c = commandes.front();
          commandes.pop_front();
          parties.push_back(prevues.front());
          prevues.pop_front();
          credits--;
          l.unlock();
          ops->send(c.data(), (uint16_t)c.size());
          l.lock();
          encore = true;
        }
        if (!donnees.empty() && acl_libres > 0 && ops->check_send_available()) {
          Octets c = donnees.front();
          donnees.pop_front();
          acl_libres--;
          l.unlock();
          ops->send(c.data(), (uint16_t)c.size());
          l.lock();
          encore = true;
        }
      }
    }
  }
  void lit(const Octets &h4) {
    if (h4[0] == 2) {
      acls.emplace_back(h4.begin() + 1, h4.end());
      cv.notify_all();
      return;
    }
    const Octets e(h4.begin() + 1, h4.end());
    if (e.size() < 2 || e.size() != 2u + e[1]) tombe("un événement mal coupé");
    bruts.push_back(e);
    if (e[0] == 0x0E || e[0] == 0x0F) {
      const bool etat = e[0] == 0x0F;
      credits = etat ? e[3] : e[2];
      const uint16_t op = etat ? (uint16_t)(e[4] | e[5] << 8) : (uint16_t)(e[3] | e[4] << 8);
      for (auto i = parties.begin(); i != parties.end(); ++i)
        if ((*i)->op == op) {
          (*i)->rep = e;
          // A Command Status gives nothing to somebody who waits on a "future": it waits for ever.
          (*i)->fini = !(etat && (*i)->futur);
          parties.erase(i);
          cv.notify_all();
          return;
        }
      if (op) orphelines++;
    } else if (e[0] == 0x03 && e[2] == 0) {
      if (!ble) tombe("première liaison : assert(controller_param.ble_supported)");
      lie = true;
      cv.notify_all();
    } else if (e[0] == 0x05) {
      lie = false;
      fermes++;
      acl_libres = acl_n;
    } else if (e[0] == 0x13) {
      acl_libres += e[5] | e[6] << 8;
    }
  }
  shared_ptr<Attente> pousse(uint16_t op, const Octets &p, bool futur) {
    lock_guard<mutex> l(m);
    auto a = make_shared<Attente>();
    a->op = op;
    a->futur = futur;
    Octets c = {1, (uint8_t)op, (uint8_t)(op >> 8), (uint8_t)p.size()};
    c.insert(c.end(), p.begin(), p.end());
    commandes.push_back(c);
    prevues.push_back(a);
    cv.notify_all();
    return a;
  }
  // As hci_packet_parser.c reads an answer: what it asserts, in its order. -1: refused, and only said.
  Octets futur(uint16_t op, const Octets &p, size_t apres, bool strict) {
    auto a = pousse(op, p, true);
    unique_lock<mutex> l(m);
    cv.wait(l, [&] { return a->fini; });
    const Octets &e = a->rep;
    char s[100];
    if (e[1] < 4 + apres) {
      snprintf(s, sizeof s, "%04x : assert(parameter_length >= %zu), il y en a %u", op, 4 + apres, e[1]);
      tombe(s);
    }
    if (e[5] && strict) {
      snprintf(s, sizeof s, "%04x : assert(stream != NULL), état %02x", op, e[5]);
      tombe(s);
    }
    return e[5] ? Octets() : Octets(e.begin() + 6, e.end());
  }
  void demarre() {
    uint8_t traits[3][8] = {};
    uint8_t derniere = 0;
    futur(0x0C03, {}, 0, false);
    Octets r = futur(0x1005, {}, 7, true);
    acl_l = (uint16_t)(r[0] | r[1] << 8);
    acl_n = acl_libres = r[3] | r[4] << 8;
    futur(0x0C33, {0xFD, 3, 0xFF, 10, 0, 0, 0}, 0, false);
    futur(0x1001, {}, 8, true);
    r = futur(0x1009, {}, 6, true);
    for (int i = 0; i < 6; i++) adresse[i] = r[(size_t)(5 - i)];
    futur(0x1002, {}, 64, true);
    const auto page = [&](uint8_t n) {
      const Octets x = futur(0x1004, {n}, 10, false);
      if (x.empty()) return n;
      if (x[0] >= 3) tombe("assert(*page_number_ptr < 3)");
      derniere = x[1];
      memcpy(traits[x[0]], &x[2], 8);
      return x[0];
    };
    if (page(0) != 0) tombe("assert(page_number == 0)");
    if (traits[0][6] & 8) futur(0x0C56, {1}, 0, false);
    if (traits[0][4] & 0x40) futur(0x0C6D, {1, 0}, 0, false);
    for (uint8_t p = 1; p <= derniere && p < 3; p++) page(p);
    if (traits[2][1] & 1) futur(0x0C7A, {1}, 0, false);
    ble = derniere >= 1 && traits[1][0] & 2;
    if (ble) {
      futur(0x200F, {}, 1, true);
      r = futur(0x2002, {}, 3, true);
      le_n = r[2];
      futur(0x201C, {}, 8, true);
      r = futur(0x2003, {}, 8, true);
      if (r[0] & 0x40) futur(0x202A, {}, 1, false);
      if (r[0] & 0x20) {
        futur(0x2024, {0xFB, 0, 0x48, 8}, 0, false);
        futur(0x2023, {}, 4, false);
      }
      futur(0x2001, Octets(8, 0xFF), 0, false);
    }
    futur(0x0C01, Octets(8, 0xFF), 0, false);
    demarrages++;
    leve = true;
  }
  // A command of the running stack. Empty: nothing answered it in that time.
  Octets commande(uint16_t op, const Octets &p, int ms = 3000) {
    auto a = pousse(op, p, false);
    unique_lock<mutex> l(m);
    return cv.wait_for(l, chrono::milliseconds(ms), [&] { return a->fini; }) ? a->rep : Octets();
  }
} bluedroid;
int Bluedroid::recoit(uint8_t *d, uint16_t n) {
  lock_guard<mutex> l(bluedroid.m);
  bluedroid.recus.emplace_back(d, d + n);
  bluedroid.cv.notify_all();
  return 0;
}
void Bluedroid::place() { bluedroid.cv.notify_all(); }
static const esp_bluedroid_hci_driver_callbacks_t RAPPELS = {Bluedroid::place, Bluedroid::recoit};
esp_err_t esp_bluedroid_attach_hci_driver(const esp_bluedroid_hci_driver_operations_t *o) {
  bluedroid.ops = o;
  return o->register_host_callback(&RAPPELS);
}
esp_err_t esp_bluedroid_init() {
  thread([] { bluedroid.tache(); }).detach();
  return ESP_OK;
}
esp_err_t esp_bluedroid_enable() {
  bluedroid.demarre();
  return ESP_OK;
}
const uint8_t *esp_bt_dev_get_address() { return bluedroid.adresse; }
esp_err_t esp_bt_config_file_path_update(const char *nom) {
  if (strlen(nom) > 15 || bluedroid.ops) return ESP_FAIL;
  bluedroid.cles = nom;
  return ESP_OK;
}
esp_err_t esp_bt_gap_register_callback(esp_bt_gap_cb_t) { return ESP_OK; }
esp_err_t esp_bt_gap_set_device_name(const char *nom) {
  Octets x(nom, nom + strlen(nom));
  x.resize(248);
  bluedroid.pousse(0x0C13, x, false);
  return ESP_OK;
}
esp_err_t esp_bt_gap_set_security_param(int, void *, uint8_t) { return ESP_OK; }
esp_err_t esp_bt_gap_set_scan_mode(int c, int d) {
  bluedroid.pousse(0x0C1A, {(uint8_t)(c * 2 + (d != 0))}, false);
  return ESP_OK;
}
esp_err_t esp_bt_gap_start_discovery(int, uint8_t, uint8_t) { return ESP_OK; }
esp_err_t esp_bt_gap_cancel_discovery() { return ESP_OK; }
int esp_bt_gap_get_bond_device_num() { return 0; }
esp_err_t esp_bt_gap_get_bond_device_list(int *n, esp_bd_addr_t *) {
  *n = 0;
  return ESP_OK;
}
esp_err_t esp_bt_gap_remove_bond_device(uint8_t *) { return ESP_OK; }
esp_err_t esp_bt_gap_read_remote_name(uint8_t *) { return ESP_OK; }
esp_err_t esp_bt_gap_pin_reply(uint8_t *, bool, uint8_t, uint8_t *) { return ESP_OK; }
esp_err_t esp_bt_gap_ssp_confirm_reply(uint8_t *, bool) { return ESP_OK; }

// ── A speaker: it answers a while after it is asked, as Bluedroid tells it ──
static struct {
  mutex m;
  esp_a2d_cb_t dit = nullptr;
  int32_t (*donne)(uint8_t *, int32_t) = nullptr;
  deque<pair<double, function<void()>>> suite;
  bool la = false, joue = false, raccrochee = false;
  int refus = 0, demandes = 0, departs = 0, arrets = 0, tirets = 0;      // tirets: 30 ms of sound sent
  bool du_son = false;                                                   // something else than silence in the last one
  int saut = 0;                                                          // the largest step from a sample to the next
  uint8_t bitpool = 0;                                                   // what the encoder was told last
  uint16_t paquets = 0;
  Octets sauts;
} enceinte;
static const uint8_t ENCEINTE[6] = {0x46, 0xE8, 1, 2, 3, 4};
struct Bitpools { uint8_t samp_freq, ch_mode, block_len, num_subbands, alloc_mthd, max_bitpool, min_bitpool; };
extern "C" {
bool __wrap_bta_av_co_audio_get_sbc_config(Bitpools *b, uint16_t *mtu);
bool __real_bta_av_co_audio_get_sbc_config(Bitpools *b, uint16_t *mtu) {
  *b = {0x20, 1, 0x10, 4, 1, 53, 2};
  *mtu = 895;
  return true;
}
void btc_a2dp_source_encoder_update() {                                  // Bluedroid does it at each start of the sound too
  Bitpools b;
  uint16_t mtu;
  __wrap_bta_av_co_audio_get_sbc_config(&b, &mtu);
  enceinte.bitpool = b.max_bitpool;
}
}
static void bientot(double ms, const function<void()> &f) {
  lock_guard<mutex> l(enceinte.m);
  enceinte.suite.push_back({temps() + ms, f});
}
static void dit_enceinte(esp_a2d_cb_event_t e, const function<void(esp_a2d_cb_param_t &)> &met) {
  esp_a2d_cb_param_t p = {};
  met(p);
  enceinte.dit(e, &p);
}
static void branche_enceinte(bool oui) {
  bientot(0, [oui] {
    enceinte.la = oui;
    if (!oui) enceinte.joue = false;
    dit_enceinte(ESP_A2D_CONNECTION_STATE_EVT, [&](auto &p) {
      p.conn_stat.state = oui ? ESP_A2D_CONNECTION_STATE_CONNECTED : ESP_A2D_CONNECTION_STATE_DISCONNECTED;
      memcpy(p.conn_stat.remote_bda, ENCEINTE, 6);
    });
  });
}
esp_err_t esp_a2d_register_callback(esp_a2d_cb_t f) {
  enceinte.dit = f;
  return ESP_OK;
}
esp_err_t esp_a2d_source_register_data_callback(int32_t (*f)(uint8_t *, int32_t)) {
  enceinte.donne = f;
  return ESP_OK;
}
esp_err_t esp_a2d_source_init() {
  thread([] {                        // Bluedroid's own task: what was promised, in order, and the sound every 30 ms
    int reste = 0;
    for (double son = 0;; dors(1)) {
      function<void()> f;
      {
        lock_guard<mutex> l(enceinte.m);
        if (!enceinte.suite.empty() && enceinte.suite.front().first <= temps()) {
          f = enceinte.suite.front().second;
          enceinte.suite.pop_front();
        }
      }
      if (f) f();
      if (!enceinte.joue || temps() - son < 30) continue;
      son = temps() - son > 200 ? temps() : son + 30;
      bool du_son = false;
      for (reste += 5292; reste >= 512; reste -= 512) {          // ten or eleven SBC frames
        alignas(4) uint8_t b[512];
        if (enceinte.donne(b, sizeof b) != (int32_t)sizeof b) tombe("le son est coupé court");
        du_son |= count(b, b + sizeof b, 0) != (long)sizeof b;
        for (size_t i = 0; i < sizeof b; i += 4) {
          static int dernier;
          const int v = (int16_t)(b[i] | b[i + 1] << 8);
          if (abs(v - dernier) > enceinte.saut) enceinte.saut = abs(v - dernier);
          dernier = v;
        }
      }
      enceinte.du_son = du_son;
      enceinte.tirets++;
    }
  }).detach();
  bientot(5, [] { dit_enceinte(ESP_A2D_PROF_STATE_EVT, [](auto &p) { p.a2d_prof_stat.init_state = ESP_A2D_INIT_SUCCESS; }); });
  return ESP_OK;
}
esp_err_t esp_a2d_source_connect(uint8_t *) {
  if (enceinte.raccrochee) branche_enceinte(true);
  enceinte.raccrochee = false;
  return ESP_OK;
}
esp_err_t esp_a2d_source_disconnect(uint8_t *a) {
  if (memcmp(a, ENCEINTE, 6)) return ESP_FAIL;
  enceinte.raccrochee = true;
  branche_enceinte(false);
  return ESP_OK;
}
esp_err_t esp_a2d_media_ctrl(esp_a2d_media_ctrl_t quoi) {
  enceinte.demandes++;
  bientot(20, [quoi] {
    const bool part = quoi == ESP_A2D_MEDIA_CTRL_START, reste = enceinte.joue;
    bool oui = enceinte.la;
    if (part && enceinte.refus) enceinte.refus--, oui = false;
    dit_enceinte(ESP_A2D_MEDIA_CTRL_ACK_EVT, [&](auto &p) {
      p.media_ctrl_stat.cmd = quoi;
      p.media_ctrl_stat.status = oui ? ESP_A2D_MEDIA_CTRL_ACK_SUCCESS : ESP_A2D_MEDIA_CTRL_ACK_FAILURE;
    });
    if (!oui || quoi == ESP_A2D_MEDIA_CTRL_CHECK_SRC_RDY || part == reste) return;
    if (part) btc_a2dp_source_encoder_update();
    enceinte.joue = part;
    (part ? enceinte.departs : enceinte.arrets)++;
    dit_enceinte(ESP_A2D_AUDIO_STATE_EVT, [&](auto &p) { p.audio_stat.state = part ? ESP_A2D_AUDIO_STATE_STARTED : ESP_A2D_AUDIO_STATE_SUSPEND; });
  });
  return ESP_OK;
}
esp_err_t esp_bt_gap_set_afh_channels(esp_bt_gap_afh_channels c) {
  enceinte.sauts.assign(c, c + 10);
  return ESP_OK;
}
esp_err_t esp_bt_gap_set_acl_pkt_types(esp_bd_addr_t a, uint16_t types) {
  if (!memcmp(a, ENCEINTE, 6)) enceinte.paquets = types;
  return ESP_OK;
}

// The Wi-Fi, which the hops may be kept away from.
namespace reseau {
void etat(Etat *e) {
  *e = {};
  e->canal = 13;
}
}  // namespace reseau

// ── The scenarios ─────────────────────────────────────────────────────────
static UsbBluetooth *moteur;
static atomic<unsigned> etats{0};      // every state it was ever seen in: what a screen that looks at the wrong moment shows
static void lance() {
  moteur = new UsbBluetooth();
  moteur->set_inquiry_seconds(0);
  moteur->set_host_stack(true);
  moteur->set_device_name("PortallOS");
  xTaskCreate([](void *) {
    moteur->setup();
    for (;; vTaskDelay(5)) moteur->loop();
  }, "bluetooth", 8192, nullptr, 8, nullptr);
  thread([] {
    for (;; dors(0.5)) etats |= 1u << (int)moteur->dongle().state;
  }).detach();
  while (!usb.dit) dors(1);
}
static const char *nom(Etat e) {
  static const char *const N[] = {"RIEN", "INTERROGEE", "PRETE", "AUTRE", "BLOQUEE", "MUETTE", "PROGRAMME", "COUPEE"};
  return N[(int)e];
}
static double attend(double ms, const function<bool()> &f) {      // how long it took, or -1
  const double t = temps();
  while (temps() - t < ms) {
    if (f()) return temps() - t;
    dors(3);
  }
  return f() ? temps() - t : -1;
}
static bool devient(Etat e, double ms) {
  const double t = attend(ms, [&] { return moteur->dongle().state == e; });
  if (t < 0) printf("  l'état est %s, pas %s, après %.0f ms\n", nom(moteur->dongle().state), nom(e), ms);
  return t >= 0;
}
static bool reste(Etat e, double ms) { return attend(ms, [&] { return moteur->dongle().state != e; }) < 0; }
// A link, then `n` packets there and back, each one once, whole and in order.
static bool relie(const uint8_t *a = nullptr) {
  Octets x = {1, 2, 3, 4, 5, 6, 0x18, 0xCC, 1, 0, 0, 0, 1};
  if (a) reverse_copy(a, a + 6, x.begin());
  bluedroid.commande(0x0405, x);
  unique_lock<mutex> l(bluedroid.m);
  return bluedroid.cv.wait_for(l, chrono::seconds(3), [] { return bluedroid.lie; });
}
static bool bavarde(unsigned n, unsigned taille, double ms) {
  size_t deja;
  vector<Octets> partis;
  {
    lock_guard<mutex> l(bluedroid.m);
    deja = bluedroid.acls.size();
    if (taille + 4 > bluedroid.acl_l) taille = bluedroid.acl_l - 4u;
    for (unsigned i = 0; i < n; i++) {
      Octets p = {2, 0x42, 0, (uint8_t)taille, (uint8_t)(taille >> 8)};
      for (unsigned k = 0; k < taille; k++) p.push_back(k < 4 ? (uint8_t)(i >> 8 * k) : (uint8_t)hasard());
      bluedroid.donnees.push_back(p);
      partis.push_back(p);
    }
    bluedroid.cv.notify_all();
  }
  const auto recus = [&] {
    lock_guard<mutex> l(bluedroid.m);
    return bluedroid.acls.size() - deja;
  };
  attend(ms, [&] { return recus() >= n; });
  dors(100);
  lock_guard<mutex> l(bluedroid.m);
  bool bon = bluedroid.acls.size() - deja == n;
  if (!bon) printf("  %zu paquets revenus sur %u\n", bluedroid.acls.size() - deja, n);
  for (size_t i = 0; bon && i < n; i++) {
    Octets p = partis[i];
    p[2] |= 0x20;
    bon = Octets(p.begin() + 1, p.end()) == bluedroid.acls[deja + i];
    if (!bon) printf("  le paquet %zu n'est pas celui qui est parti\n", i);
  }
  return bon;
}
static bool vue(Controleur &c, uint16_t op) {
  return avec_bus([&] { return count(c.vues.begin(), c.vues.end(), op) != 0; });
}
static int vues_le(Controleur &c) {
  return avec_bus([&] {
    return (int)count_if(c.vues.begin(), c.vues.end(), [](uint16_t op) { return op >> 10 == 8 || op == 0x0C6D; });
  });
}

// Away and back, the same one: Bluetooth goes on, and the dongle is told what changed meanwhile.
static void part_et_revient(Peripherique &p, Controleur &c) {
  const int demarrages = bluedroid.demarrages;
  debranche();
  VERIFIE(attend(400, [] { return moteur->dongle().state == Etat::NONE; }) >= 0, "%s", nom(moteur->dongle().state));
  VERIFIE(attend(400, [] {
            lock_guard<mutex> l(bluedroid.m);
            return !bluedroid.lie;
          }) >= 0, "la liaison est dite fermée");
  VERIFIE(!moteur->dongle_there(), "plus de clé");
  VERIFIE(!bluedroid.commande(0x0C1A, {3}).empty(), "une commande sans clé trouve sa réponse");
  VERIFIE(!bluedroid.commande(0x2001, Octets(8, 1)).empty(), "une commande LE aussi");
  branche(&p);
  VERIFIE(devient(Etat::READY, 12000), "revenue");
  VERIFIE(bluedroid.demarrages == demarrages, "sans redémarrer Bluedroid");
  VERIFIE(avec_bus([&] { return c.regles[0x0C1A]; }) == Octets{3}, "elle a le dernier réglage");
  VERIFIE(relie(), "une liaison");
  VERIFIE(bavarde(60, 500, 6000), "des données");
}

static void moderne() {
  static CleUsb p(TPLINK, 0x2357, 0x0604);
  lance();
  branche(&p);
  VERIFIE(devient(Etat::READY, 8000), "démarrée");
  VERIFIE(bluedroid.ble && moteur->dongle().le && !moteur->dongle().serial, "ses deux moitiés");
  VERIFIE(!strcmp(moteur->dongle().name, "Une radio 5.1") && !strcmp(moteur->dongle().bluetooth, "5.1"), "%s", moteur->dongle().name);
  VERIFIE(vue(p.c, 0x0C6D) && vue(p.c, 0x2002) && vue(p.c, 0x2001), "les questions LE vont jusqu'à elle");
  // Byte for byte what the dongle said, from Bluedroid's start on.
  dors(300);
  {
    const auto dits = avec_bus([&] { return p.c.dits; });
    lock_guard<mutex> l(bluedroid.m);
    const size_t n = bluedroid.bruts.size();
    VERIFIE(n > 20 && n <= dits.size() && equal(bluedroid.bruts.begin(), bluedroid.bruts.end(), dits.end() - (long)n), "%zu événements", n);
  }
  VERIFIE(relie(), "une liaison");
  VERIFIE(bavarde(200, 700, 8000), "des données");
  part_et_revient(p, p.c);
  part_et_revient(p, p.c);
}

static void vieille(Radio r) {
  static CleUsb p(r, 0x0A12, 0x0001);
  lance();
  branche(&p);
  VERIFIE(devient(Etat::READY, 8000), "démarrée");
  VERIFIE(bluedroid.ble, "Bluedroid croit au LE");
  VERIFIE(!moteur->dongle().le && !vues_le(p.c), "elle n'en a pas, et n'en entend pas parler");
  VERIFIE(bluedroid.acl_n == r.acl_n && bluedroid.le_n > 0, "%d et %d tampons", bluedroid.acl_n, bluedroid.le_n);
  VERIFIE(relie(), "une liaison");
  VERIFIE(bavarde(100, 300, 6000), "des données");
  VERIFIE(bluedroid.commande(0x2018, {}).size() >= 14, "LE Rand");
  VERIFIE(bluedroid.commande(0x200D, Octets(25)).at(0) == 0x0F, "LE Create Connection : refusée comme il faut");
  part_et_revient(p, p.c);
  VERIFIE(!vues_le(p.c), "toujours pas");
}
static void csr() { vieille(CSR); }
static void csr11(int refus) {       // 1.1: no list of commands, no pages
  Radio r = CSR;
  r.lmp = 1;
  r.inconnues = {0x1002, 0x1004, 0x0C33, 0x0C45};
  r.refus = refus ? Radio::ETAT : Radio::COURT;
  vieille(r);
}
static void csr11_court() { csr11(0); }
static void csr11_statut() { csr11(1); }

static void copie() {
  static CleUsb p(COPIE, 0x0A12, 0x0001);
  lance();
  branche(&p);
  VERIFIE(devient(Etat::READY, 8000), "démarrée");
  VERIFIE(bluedroid.ble && moteur->dongle().le, "du LE");
  VERIFIE(bluedroid.acl_n == 6 && bluedroid.le_n == 4, "%d et %d tampons", bluedroid.acl_n, bluedroid.le_n);
  p.c.r.inconnues.insert(0xFC00);
  VERIFIE(!moteur->limit_power(-20) && p.c.maxi == 4 && !bluedroid.orphelines, "une copie ne se laisse pas régler");
  VERIFIE(relie(), "une liaison");
  VERIFIE(bavarde(100, 300, 6000), "des données");
  part_et_revient(p, p.c);
}

static void atom() {
  static CleSerie p(CleSerie::DONGLE);
  lance();
  branche(&p);
  VERIFIE(devient(Etat::READY, 9000), "démarrée");
  const auto d = moteur->dongle();
  VERIFIE(d.serial && d.le && d.firmware[0] == 2 && d.vendor == 0x0403 && !strcmp(d.name, "ESP32"), "%s %d.%d.%d", d.name, d.firmware[0], d.firmware[1], d.firmware[2]);
  VERIFIE(p.resets == 1 && p.latence == 2 && !p.reset, "%u remises à zéro", p.resets);
  dors(300);
  {
    const auto dits = avec_bus([&] { return p.c.dits; });
    lock_guard<mutex> l(bluedroid.m);
    const size_t n = bluedroid.bruts.size();
    VERIFIE(n > 20 && n <= dits.size() && equal(bluedroid.bruts.begin(), bluedroid.bruts.end(), dits.end() - (long)n), "%zu événements", n);
  }
  VERIFIE(relie(), "une liaison");
  VERIFIE(bavarde(150, 600, 9000), "des données");
  part_et_revient(p, p.c);
}

// Bytes lost and changed on the way, much more than on the real board: nothing of it shows above the line.
static void atom_pertes() {
  static CleSerie p(CleSerie::DONGLE);
  lance();
  branche(&p);
  VERIFIE(devient(Etat::READY, 9000), "démarrée");
  VERIFIE(relie(), "une liaison");
  avec_bus([] { p.perd = p.change = 1. / 3000; });
  VERIFIE(bavarde(250, 600, 25000), "des données malgré les trous");
  avec_bus([] { p.perd = p.change = 0; });
  const SerialCounts n = serial_counts();
  VERIFIE(p.trous > 20 && n.gaps > 10, "%u octets touchés, %u trous rattrapés, %u trames abîmées", p.trous, n.gaps, n.damaged);
  VERIFIE(moteur->dongle().state == Etat::READY && p.resets == 1, "la ligne a tenu");
  printf("  %u octets touchés : %u trous rattrapés, %u trames abîmées\n", p.trous, n.gaps, n.damaged);
}

// The ESP32 restarts by itself, falls silent, comes back; the line is opened again each time.
static void atom_chute() {
  static CleSerie p(CleSerie::DONGLE);
  lance();
  branche(&p);
  VERIFIE(devient(Etat::READY, 9000), "démarrée");
  VERIFIE(relie(), "une liaison");
  for (int i = 0; i < 2; i++) {
    avec_bus([] { p.demarre(4); });
    VERIFIE(attend(1500, [] { return moteur->dongle().state != Etat::READY; }) >= 0, "la chute est vue");
    VERIFIE(devient(Etat::READY, 12000), "reprise");
    VERIFIE(bluedroid.demarrages == 1 && bluedroid.fermes == i + 1, "%d démarrages, %d liaisons fermées", bluedroid.demarrages, bluedroid.fermes);
    VERIFIE(relie(), "une liaison");
    VERIFIE(bavarde(50, 600, 5000), "des données");
  }
  avec_bus([] { p.programme = CleSerie::MUET; p.demarre(4); });
  VERIFIE(attend(5000, [] { return moteur->dongle().state != Etat::READY; }) >= 0, "le silence est vu");
  VERIFIE(devient(Etat::WRONG_FIRMWARE, 16000), "dite muette");
  avec_bus([] { p.programme = CleSerie::DONGLE; });
  VERIFIE(devient(Etat::READY, 40000), "reprise dès qu'elle répond");
  VERIFIE(bluedroid.demarrages == 1, "%d démarrages", bluedroid.demarrages);
}

// Boards that are no dongle: said so, and left alone; the next dongle is taken.
static void pas_une_cle(CleSerie::Programme quoi) {
  static CleSerie p(quoi);
  static CleUsb q(CSR, 0x0A12, 0x0001);
  lance();
  branche(&p);
  VERIFIE(reste(Etat::ASKING, 1200) || moteur->dongle().state == Etat::NONE, "%s", nom(moteur->dongle().state));
  VERIFIE(devient(Etat::WRONG_FIRMWARE, 16000), "reconnue pour ce qu'elle est");
  VERIFIE(p.resets == 2, "%u essais", p.resets);
  VERIFIE(reste(Etat::WRONG_FIRMWARE, 3000), "et laissée tranquille");
  VERIFIE(p.resets == 2, "%u essais", p.resets);
  debranche();
  VERIFIE(devient(Etat::NONE, 300), "partie");
  branche(&q);
  VERIFIE(devient(Etat::READY, 9000), "la clé d'après");
  VERIFIE(relie(), "une liaison");
}
static void ancien() { pas_une_cle(CleSerie::ANCIEN); }
static void bavard() { pas_une_cle(CleSerie::BAVARD); }
static void muet() { pas_une_cle(CleSerie::MUET); }

// One dongle in place of another: only a restart gives Bluetooth the second one, and the first one is taken back.
static void autre() {
  static CleUsb p(TPLINK, 0x2357, 0x0604), q(CSR, 0x0A12, 0x0001);
  static CleSerie a(CleSerie::DONGLE);
  lance();
  branche(&p);
  VERIFIE(devient(Etat::READY, 8000), "démarrée");
  debranche();
  dors(500);
  branche(&a);
  VERIFIE(devient(Etat::OTHER, 9000), "l'Atom : une autre");
  VERIFIE(!moteur->dongle_there() && moteur->dongle().serial, "pas celle de Bluetooth");
  debranche();
  VERIFIE(devient(Etat::NONE, 300), "partie");
  dors(300);
  branche(&q);
  VERIFIE(devient(Etat::OTHER, 9000), "la CSR : une autre");
  debranche();
  dors(300);
  branche(&p);
  VERIFIE(devient(Etat::READY, 9000), "la première revient");
  VERIFIE(bluedroid.demarrages == 1, "%d démarrages", bluedroid.demarrages);
  VERIFIE(relie(), "une liaison");
  VERIFIE(bavarde(50, 600, 5000), "des données");
}

// Pulled out while Bluedroid starts on it.
static void coupee() {
  static CleUsb p(TPLINK, 0x2357, 0x0604);
  lance();
  branche(&p);
  VERIFIE(attend(8000, [] { return vue(p.c, 0x1002); }) >= 0, "Bluedroid démarre");
  VERIFIE(moteur->dongle().state == Etat::ASKING, "%s", nom(moteur->dongle().state));
  debranche();
  VERIFIE(devient(Etat::STUCK, 1500), "dit que seul un redémarrage aide");
  branche(&p);
  VERIFIE(reste(Etat::STUCK, 1500), "%s", nom(moteur->dongle().state));
}
// One of the start's commands is never answered.
static void reste_muette() {
  Radio r = TPLINK;
  r.muettes = {0x2003};
  static CleUsb p(r, 0x2357, 0x0604);
  lance();
  branche(&p);
  VERIFIE(attend(8000, [] { return vue(p.c, 0x2003); }) >= 0, "Bluedroid démarre");
  VERIFIE(reste(Etat::ASKING, 15000), "%s", nom(moteur->dongle().state));
  VERIFIE(devient(Etat::STUCK, 8000), "dit que seul un redémarrage aide");
}

// In and out, by somebody in a hurry.
static void presse() {
  static CleUsb p(TPLINK, 0x2357, 0x0604), q(CSR, 0x0A12, 0x0001);
  static CleSerie a(CleSerie::DONGLE);
  lance();
  branche(&p);
  VERIFIE(devient(Etat::READY, 8000), "démarrée");
  VERIFIE(relie(), "une liaison");
  Peripherique *const tour[] = {&p, &a, &q, &p, &p, &a, &p, &q, &a, &p, &p, &q};
  int i = 0;
  for (Peripherique *x : tour) {
    debranche();
    dors(30 + 90 * (i % 4));
    branche(x, 60);
    dors(40 + 350 * (i++ % 5));
  }
  debranche();
  dors(200);
  branche(&p);
  VERIFIE(devient(Etat::READY, 15000), "tout s'est remis");
  VERIFIE(bluedroid.demarrages == 1, "%d démarrages", bluedroid.demarrages);
  VERIFIE(relie(), "une liaison");
  VERIFIE(bavarde(100, 600, 6000), "des données");
  // The loop, the two readers, and nobody else.
  VERIFIE(attend(4000, [] { return taches <= 3; }) >= 0, "%d tâches", (int)taches);
}

// Every dongle has its own devices, here over three starts of the panel.
static void listes(int etape) {
  static CleUsb p(TPLINK, 0x2357, 0x0604);
  static CleSerie a(CleSerie::DONGLE);
  static const uint8_t manette[6] = {0x00, 0x04, 0x4B, 1, 2, 3}, volant[6] = {0x98, 0xB6, 0xE9, 4, 5, 6};
  lance();
  if (etape == 2) branche(&a);
  else branche(&p);
  VERIFIE(devient(Etat::READY, 9000), "démarrée");
  dors(200);
  const auto connue = [](const uint8_t *qui) {
    int n = 0;
    for (uint8_t i = 0; i < MAX_INPUTS; i++) n += moteur->input_device(i).used && !memcmp(moteur->input_device(i).addr, qui, 6);
    return n == 1;
  };
  VERIFIE(bluedroid.cles == (etape == 2 ? "bt_c4010203" : "bt_22102030"), "%s", bluedroid.cles.c_str());
  VERIFIE(connue(manette) == (etape == 3), "la manette de la première clé, étape %d", etape);
  VERIFIE(!connue(volant), "celle de l'autre, étape %d", etape);
  if (etape < 3) {
    moteur->on_hid_open(etape == 1 ? manette : volant, 1);
    dors(100);
    VERIFIE(connue(etape == 1 ? manette : volant), "retenue");
  }
}

// The same as the screen sees it, through main/bluetooth.cpp.
static bluetooth::Etat vu() {
  bluetooth::Etat e;
  bluetooth::etat(&e);
  return e;
}
static bool affiche(Cle c, double ms) {
  const double t = attend(ms, [&] { return vu().cle == c; });
  if (t < 0) printf("  l'écran dit %s, pas %s, après %.0f ms\n", nom((Etat)vu().cle), nom((Etat)c), ms);
  return t >= 0;
}
static void ecran() {
  static CleSerie a(CleSerie::DONGLE), b(CleSerie::BAVARD);
  static CleUsb q(CSR, 0x0A12, 0x0001);
  bluetooth::lance(false);
  thread([] {
    for (;; dors(0.5)) etats |= 1u << (int)vu().cle;
  }).detach();
  while (!usb.dit) dors(1);
  dors(300);
  const auto rien = [] {
    const bluetooth::Etat e = vu();
    return e.cle == Cle::ABSENTE && !e.vid && !e.cle_dite[0];
  };
  VERIFIE(rien(), "%s", vu().cle_dite);
  branche(&a);
  VERIFIE(affiche(Cle::DEMARRE, 900), "l'Atom démarre");
  VERIFIE(affiche(Cle::PRETE, 9000), "l'Atom est prêt");
  bluetooth::Etat e = vu();
  VERIFIE(!strcmp(e.cle_dite, "ESP32 2.0.0, Bluetooth 4.2") && e.vid == 0x0403 && e.pid == 0x6001 && e.serie && e.le,
          "%s, %04x:%04x", e.cle_dite, e.vid, e.pid);
  VERIFIE(relie(), "une liaison");
  avec_bus([] { a.perd = a.change = 1. / 2000; });
  VERIFIE(bavarde(80, 600, 9000), "des données malgré les trous");
  avec_bus([] { a.perd = a.change = 0; });
  VERIFIE(attend(600, [] { return vu().trous && vu().abimees; }) >= 0, "comptés : %u, %u", vu().trous, vu().abimees);
  debranche();
  VERIFIE(affiche(Cle::ABSENTE, 700) && rien(), "partie : %s", vu().cle_dite);
  branche(&q);
  VERIFIE(affiche(Cle::AUTRE, 9000), "la CSR : une autre");
  e = vu();
  VERIFIE(!strcmp(e.cle_dite, "Qualcomm/CSR, Bluetooth 2.0 + EDR") && e.vid == 0x0A12 && !e.serie && !e.le && !e.trous,
          "%s, %04x:%04x", e.cle_dite, e.vid, e.pid);
  debranche();
  dors(300);
  branche(&b);
  VERIFIE(affiche(Cle::PROGRAMME, 16000), "une carte sans programme");
  VERIFIE(!vu().cle_dite[0], "%s", vu().cle_dite);
}
// The sound: held on silence, stopped at once, left to itself; a speaker that refuses to start; what the bench tries.
static void son() {
  static CleUsb p(TPLINK, 0x2357, 0x0604);
  bluetooth::lance(false);
  while (!usb.dit) dors(1);
  branche(&p);
  VERIFIE(affiche(Cle::PRETE, 9000), "démarrée");
  const auto joue = [](bool oui, double ms) { return attend(ms, [&] { return enceinte.joue == oui && vu().joue == oui; }); };
  dors(300);
  VERIFIE(!bluetooth::enceinte_la() && !enceinte.demandes, "rien sans enceinte");
  branche_enceinte(true);
  VERIFIE(joue(true, 1500) >= 0, "le son part dès qu'elle est là");
  VERIFIE(bluetooth::enceinte_la() && vu().nb_enceintes == 1 && vu().enceintes[0].la, "l'enceinte se voit");
  bluetooth::regle_son(bluetooth::Son::COUPE);
  double t = joue(false, 3000);
  VERIFIE(t >= 0 && t < 700, "coupé tout de suite : %.0f ms", t);
  VERIFIE(joue(true, 2000) < 0, "et le reste");
  // A game's sound, without a word to the engine, starts it again; ten seconds after the last of it, it rests.
  static const int16_t trames[882] = {1, -1, 2, -2};
  for (int i = 0; i < 100; i++, dors(10)) bluetooth::joue(trames, 441);
  VERIFIE(joue(true, 0) >= 0 && enceinte.du_son, "le jeu a son son");
  // The Wi-Fi falls silent for 180 ms, then for 120: one hole, without a click, and enough in hand the next time.
  static int16_t la[2 * 882];                    // 20 ms of 200 Hz, as loud as can be
  for (int i = 0; i < 882; i++) la[2 * i] = la[2 * i + 1] = (int16_t)lround(32767 * sin(2 * M_PI * 4 * i / 882));
  const uint32_t trous = bluetooth::attente().coupures;
  enceinte.saut = 0;
  const double debut = temps();
  for (int i = 0; i < 110; i++) {
    const double quand = debut + 20 * (i >= 40 && i < 48 ? 48 : i >= 80 && i < 85 ? 85 : i);
    while (temps() < quand) dors(0.5);
    bluetooth::joue(la, 882);
  }
  const bluetooth::Attente a = bluetooth::attente();
  VERIFIE(a.coupures - trous == 1 && a.voulu > 26000 && a.voulu < 44101, "%u coupures, %u octets d'avance", a.coupures - trous, a.voulu);
  VERIFIE(enceinte.saut > 800 && enceinte.saut < 1600, "un claquement : %d", enceinte.saut);
  t = joue(false, 14000);
  VERIFIE(t > 9000 && t < 11500, "se tait au bout de %.0f ms", t);
  // Held: longer than that, on silence.
  bluetooth::regle_son(bluetooth::Son::TENU);
  VERIFIE(joue(true, 2000) >= 0, "tenu");
  int avant = enceinte.tirets;
  VERIFIE(joue(false, 12000) < 0 && !enceinte.du_son, "et toujours, sur du silence");
  VERIFIE(enceinte.tirets - avant > 300, "%d fois 30 ms de son en 12 s", enceinte.tirets - avant);
  // On the air.
  bluetooth::regle_air({35, 3, 11, 0});
  VERIFIE(attend(500, [] { return enceinte.bitpool == 35 && enceinte.paquets == 0x111A; }) >= 0, "bitpool %d, paquets %04x", enceinte.bitpool, enceinte.paquets);
  VERIFIE(enceinte.sauts == Octets({0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x07, 0, 0}), "loin du canal 13");
  bluetooth::regle_son(bluetooth::Son::COUPE);
  VERIFIE(joue(false, 1000) >= 0, "coupé");
  bluetooth::regle_son(bluetooth::Son::TENU);
  VERIFIE(joue(true, 1000) >= 0 && enceinte.bitpool == 35, "repart au même bitpool : %d", enceinte.bitpool);
  bluetooth::regle_air({});
  VERIFIE(attend(500, [] { return enceinte.bitpool == 53 && enceinte.paquets == 0xCC18; }) >= 0, "bitpool %d, paquets %04x", enceinte.bitpool, enceinte.paquets);
  VERIFIE(enceinte.sauts == Octets({0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x7F}), "partout");
  // It refuses twice: asked again, a few seconds apart, and not all the time.
  bluetooth::regle_son(bluetooth::Son::COUPE);
  VERIFIE(joue(false, 1000) >= 0, "coupé");
  enceinte.refus = 2;
  avant = enceinte.demandes;
  bluetooth::regle_son(bluetooth::Son::TENU);
  t = joue(true, 12000);
  VERIFIE(t > 7000 && t < 10000, "repart après deux refus : %.0f ms", t);
  VERIFIE(enceinte.demandes - avant == 6, "%d demandes", enceinte.demandes - avant);
  // Away and back.
  branche_enceinte(false);
  VERIFIE(attend(1000, [] { return !vu().joue && !vu().enceintes[0].la; }) >= 0, "partie");
  bluetooth::regle_air({35, 0, 0, 0});           // nobody to tell: no harm
  dors(300);
  branche_enceinte(true);
  VERIFIE(joue(true, 2000) >= 0, "revenue, tenue");
  bluetooth::regle_son(bluetooth::Son::LIBRE);
  t = joue(false, 14000);
  VERIFIE(t > 9000 && t < 11500, "à elle-même : se tait au bout de %.0f ms", t);
}
// The dongle asked behind Bluedroid's back, how strong it sends and what it hears of the speaker, while Bluedroid asks
// it something all the time. Then the sound made and not sent, with the USB at work all the same.
static void radio_de(Peripherique &p, Controleur &c, bool csr) {
  static constexpr int16_t RIEN = bluetooth::Lien::INCONNU;
  bluetooth::lance(false);
  while (!usb.dit) dors(1);
  branche(&p);
  VERIFIE(affiche(Cle::PRETE, 9000), "démarrée");
  bluetooth::Lien l = {};
  VERIFIE(bluetooth::lien(&l) && !l.la && l.depart == (csr ? 4 : RIEN) && l.maxi == l.depart && l.puissance == RIEN && l.canaux == RIEN,
          "sans enceinte : %d %d %d", l.depart, l.maxi, l.puissance);
  VERIFIE(relie(ENCEINTE), "une liaison");
  branche_enceinte(true);
  VERIFIE(attend(1500, [] { return vu().joue; }) >= 0, "elle joue");
  atomic<bool> assez{false};
  atomic<int> sans_reponse{0}, refusees{0}, demandes{0};
  thread bavard([&] {
    for (; !assez; demandes++) {
      const size_t n = bluedroid.commande(0x1009, {}).size();
      sans_reponse += !n;
      refusees += n && n != 12;
    }
  });
  const auto lien = [&](int depart, int puissance) {
    const bool oui = bluetooth::lien(&l) && l.la && l.depart == (csr ? depart : RIEN) && l.maxi == l.depart && l.puissance == puissance && l.qualite == 200 &&
                     l.rssi == -3 && l.canaux == 59;
    if (!oui) printf("  %d %d %d %d %d %d\n", l.depart, l.maxi, l.puissance, l.qualite, l.rssi, l.canaux);
    return oui;
  };
  VERIFIE(lien(4, 4), "comme elle est");
  bluetooth::regle_air({0, 0, 0, -20});
  dors(200);
  VERIFIE(lien(-20, 4), "moins forte, pour la prochaine liaison");
  VERIFIE(relie(ENCEINTE) && lien(-20, csr ? -20 : 4), "et celle-ci l'est");
  bluetooth::regle_air({});
  dors(200);
  VERIFIE(lien(4, csr ? -20 : 4), "à nouveau la sienne");
  bluetooth::choisit({35, 0, 11, -12});
  dors(200);
  VERIFIE(lien(-12, csr ? -20 : 4) && enceinte.bitpool == 35 && bluetooth::choix() == bluetooth::Air({35, 0, 11, -12}), "choisi pour de bon : %d", enceinte.bitpool);
  enceinte.sauts.clear();
  enceinte.paquets = 0;
  dors(400);
  VERIFIE(enceinte.sauts.empty() && !enceinte.paquets, "et rien n'est redit pour rien");
  bluetooth::rappelle();
  VERIFIE(attend(600, [] { return !bluetooth::enceinte_la(); }) >= 0, "raccrochée");
  VERIFIE(attend(4000, [] { return bluetooth::enceinte_la(); }) >= 0, "puis rappelée");

  // 30 ms of sound: a packet in two pieces, twice. A short one, for a pad, goes its way whatever happens.
  const auto chante = [&](int ms) {
    const auto pousse = [](uint8_t bouts, size_t n, uint16_t l2cap, uint8_t canal) {
      Octets o = {2, 0x42, bouts, (uint8_t)n, (uint8_t)(n >> 8)};
      if (bouts != 0x10) o.insert(o.end(), {(uint8_t)l2cap, (uint8_t)(l2cap >> 8), canal, 0});
      o.resize(5 + n, 0x55);
      bluedroid.donnees.push_back(o);
    };
    for (int t = 0; t < ms; t += 30, dors(30)) {
      lock_guard<mutex> x(bluedroid.m);
      for (int i = 0; i < 2; i++) pousse(0x20, 306, 608, 0x45), pousse(0x10, 306, 0, 0);
      pousse(0x20, 20, 16, 0x46);
      bluedroid.cv.notify_all();
    }
  };
  const auto essaie = [&](bluetooth::Muet m, size_t *radio, size_t *usb, int *noms) {
    bluetooth::regle_muet(m);
    dors(100);
    const auto compte = [&] { return avec_bus([&] { return make_pair(c.emis, (int)count(c.vues.begin(), c.vues.end(), 0x0C13)); }); };
    const auto avant = compte();
    const bluetooth::Trafic a = bluetooth::trafic();
    chante(3000);
    dors(300);
    const auto apres = compte();
    const bluetooth::Trafic z = bluetooth::trafic();
    *radio = apres.first - avant.first;
    *usb = z.usb - a.usb;
    *noms = apres.second - avant.second;
    lock_guard<mutex> x(bluedroid.m);
    VERIFIE(z.radio - a.radio == *radio, "compté : %u, passé : %zu", z.radio - a.radio, *radio);
    VERIFIE(bluedroid.donnees.empty() && bluedroid.acl_libres == bluedroid.acl_n, "%zu attendent, %d places sur %d", bluedroid.donnees.size(), bluedroid.acl_libres, bluedroid.acl_n);
  };
  const size_t son = 100 * 4 * 310, court = 100 * 24;
  size_t radio, usb;
  int noms;
  essaie(bluetooth::Muet::NON, &radio, &usb, &noms);
  VERIFIE(radio == son + court && usb > radio && !noms, "%zu, %zu, %d", radio, usb, noms);
  essaie(bluetooth::Muet::USB, &radio, &usb, &noms);
  VERIFIE(radio == court && usb > son && abs(noms * 251 - (int)son) < 600, "%zu, %zu, %d noms", radio, usb, noms);
  VERIFIE(avec_bus([&] { return string((const char *)c.regles[0x0C13].data()); }) == "PortallOS", "elle a toujours le même nom");
  essaie(bluetooth::Muet::TOUT, &radio, &usb, &noms);
  VERIFIE(radio == court && usb < son && !noms, "%zu, %zu, %d", radio, usb, noms);
  essaie(bluetooth::Muet::NON, &radio, &usb, &noms);
  VERIFIE(radio == son + court && !noms, "%zu, %d", radio, noms);
  VERIFIE(!refusees && demandes > 200, "%d refusées sur %d", refusees.load(), demandes.load());
  // Unplugged in the middle of it all, and back: what is chosen is told again.
  bluetooth::regle_muet(bluetooth::Muet::USB);
  chante(300);
  debranche();
  VERIFIE(bluetooth::lien(&l) && l.depart == RIEN && l.maxi == RIEN && l.puissance == RIEN, "%d %d %d", l.depart, l.maxi, l.puissance);
  branche(&p);
  VERIFIE(affiche(Cle::PRETE, 9000), "revenue");
  VERIFIE(attend(1000, [&] { return !csr || (c.maxi == -12 && c.depart == -12); }) >= 0, "%d %d", c.depart, c.maxi);
  assez = true;
  bavard.join();
  VERIFIE(!sans_reponse, "%d sans réponse sur %d", sans_reponse.load(), demandes.load());
  lock_guard<mutex> x(bluedroid.m);
  VERIFIE(!bluedroid.orphelines, "%d réponses qu'il n'attendait pas", bluedroid.orphelines);
  VERIFIE(none_of(bluedroid.bruts.begin(), bluedroid.bruts.end(), [](const Octets &e) { return e[0] == 0xFF; }), "et rien du fabricant");
}
static void radio() {
  static CleUsb p(CSR, 0x0A12, 0x0001);
  radio_de(p, p.c, true);
}
static void radio_atom() {
  static CleSerie p(CleSerie::DONGLE);
  radio_de(p, p.c, false);
}
// Started without Bluetooth: nothing the pages or the sound ask for may need the engine.
static void sans() {
  bluetooth::lance(true);
  for (int i = 0; i < 20; i++) {
    bluetooth::associe();
    bluetooth::enceinte(0);
    bluetooth::oublie_enceinte(0);
    bluetooth::oublie_manette(0);
    bluetooth::regle_son(bluetooth::Son::TENU);
    bluetooth::regle_air({35, 3, 11, 0});
    bluetooth::regle_muet(bluetooth::Muet::USB);
    bluetooth::rappelle();
  }
  bluetooth::Lien l;
  VERIFIE(!bluetooth::lien(&l) && !bluetooth::trafic().usb, "personne à qui demander");
  static const int16_t silence[64] = {};
  bluetooth::joue(silence, 32);
  VERIFIE(!bluetooth::enceinte_la() && !bluetooth::attente().voulu, "pas d'enceinte");
  VERIFIE(vu().cle == Cle::COUPEE && !vu().nb_enceintes && !vu().nb_manettes, "%s", vu().cle_dite);
  VERIFIE(!usb.dit && !taches, "rien n'est lancé");
}

int main(int n, char **v) {
  if (n < 3) return 2;
  dossier = v[1];
  nvs_lit();
  setvbuf(stderr, nullptr, _IOLBF, 0);
  const string quoi = v[2];
  static const map<string, void (*)()> tous = {
      {"moderne", moderne}, {"csr", csr}, {"csr11_court", csr11_court}, {"csr11_statut", csr11_statut}, {"copie", copie},
      {"atom", atom}, {"atom_pertes", atom_pertes}, {"atom_chute", atom_chute}, {"ancien", ancien}, {"bavard", bavard},
      {"muet", muet}, {"autre", autre}, {"coupee", coupee}, {"reste_muette", reste_muette}, {"presse", presse},
      {"ecran", ecran}, {"son", son}, {"radio", radio}, {"radio_atom", radio_atom}, {"sans", sans}};
  if (quoi == "listes" && n > 3) listes(atoi(v[3]));
  else if (tous.count(quoi)) tous.at(quoi)();
  else return 2;
  dors(100);                         // whoever writes the states down has seen the last one too
  const auto passe_par = [](Etat e) { return (etats >> (int)e & 1) != 0; };
  VERIFIE(passe_par(Etat::STUCK) == (quoi == "coupee" || quoi == "reste_muette"), "bloquée ?");
  VERIFIE(passe_par(Etat::OTHER) == (quoi == "autre" || quoi == "presse" || quoi == "ecran"), "une autre ?");
  VERIFIE(passe_par(Etat::SILENT) == false, "muette ?");
  if (usb.mauvaise_bascule) VERIFIE(quoi == "presse", "%u paquets perdus par DATA0/DATA1", usb.mauvaise_bascule);
  if (bluedroid.orphelines) VERIFIE(false, "%d réponses que personne n'attendait", bluedroid.orphelines);
  printf("%s : %d vérifications, %d ratées (%.0f s)\n", quoi.c_str(), faits, rates, temps() / 1000);
  fflush(stdout);
  _exit(rates != 0);
}
