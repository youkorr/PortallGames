// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "bluetooth.h"

#include <string>
#include <string.h>
#include "esp_log.h"
#include "firmware_rtl.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "manettes.h"
#include "usb_bluetooth.h"

namespace bluetooth {
using namespace esphome::usb_bluetooth;
static_assert(MAX_INPUTS <= MAX_MANETTES && MAX_SINKS <= MAX_ENCEINTES, "the pages show every device");

static UsbBluetooth *moteur;
static QueueHandle_t demandes;
static SemaphoreHandle_t verrou;
static Etat ici;
struct Ordre {
  enum Quoi : uint8_t { ASSOCIE, ENCEINTE, OUBLIE_ENCEINTE, OUBLIE_MANETTE } quoi;
  uint8_t place;
};
// The rows shown, and the engine's slot of each.
static uint8_t place_manette[MAX_MANETTES];

// "NAME (AA:BB:CC:DD:EE:FF) connected", or the address alone.
static void nom(char *vers, size_t n, const std::string &dit) {
  size_t fin = dit.rfind(" (");
  if (fin == std::string::npos) fin = dit.find(' ');
  strlcpy(vers, dit.substr(0, fin).c_str(), n);
}

static void regarde() {
  Etat e = {};
  uint8_t places[MAX_MANETTES] = {};
  e.dongle = moteur->dongle_there();
  e.joue = moteur->speaker_playing();
  e.recherche = (uint8_t)((moteur->scan_left_ms() + 999) / 1000);
  for (uint8_t i = 0; i < MAX_SINKS; i++) {
    const std::string s = moteur->describe_speaker(i);
    if (s == "none") break;                      // they are kept in a row
    Appareil &a = e.enceintes[e.nb_enceintes++];
    nom(a.nom, sizeof a.nom, s);
    a.choisi = s.find("not in use") == std::string::npos;
    a.la = e.dongle && (s.find(") connected") != std::string::npos ||
                        (s.size() >= 27 && s.compare(17, 10, " connected") == 0));   // no name known
    a.batterie = -1;
  }
  for (uint8_t i = 0; i < MAX_INPUTS; i++) {
    const InputDevice &d = moteur->input_device(i);
    manettes::presence(i, d.used && d.open && e.dongle, d.name);
    if (!d.used) continue;
    places[e.nb_manettes] = i;
    Appareil &a = e.manettes[e.nb_manettes++];
    if (d.name[0]) strlcpy(a.nom, d.name, sizeof a.nom);
    else snprintf(a.nom, sizeof a.nom, "%02X:%02X:%02X:%02X:%02X:%02X", d.addr[0], d.addr[1], d.addr[2], d.addr[3], d.addr[4], d.addr[5]);
    a.la = a.choisi = d.open && e.dongle;
    a.batterie = d.battery;
  }
  xSemaphoreTake(verrou, portMAX_DELAY);
  ici = e;
  memcpy(place_manette, places, sizeof places);
  xSemaphoreGive(verrou);
}

static void fais(const Ordre &o) {
  switch (o.quoi) {
    case Ordre::ASSOCIE: moteur->pair(); break;
    case Ordre::ENCEINTE: moteur->use_speaker(o.place); break;
    case Ordre::OUBLIE_ENCEINTE: moteur->forget_speaker_slot(o.place); break;
    case Ordre::OUBLIE_MANETTE: moteur->forget_input(o.place); break;
  }
}
static void tache(void *) {
  moteur->setup();
  for (uint32_t tour = 0;; tour++) {
    moteur->loop();
    Ordre o;
    while (xQueueReceive(demandes, &o, 0)) {
      fais(o);
      tour = 0;
    }
    if (tour % 50 == 0) regarde();               // four times a second
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

void lance() {
  manettes::lance();
  demandes = xQueueCreate(8, sizeof(Ordre));
  verrou = xSemaphoreCreateMutex();
  moteur = new UsbBluetooth();
  moteur->set_high_speed(true);                  // the board's USB socket
  moteur->set_inquiry_seconds(0);                // no scan at start: it would hold the Wi-Fi down
  moteur->set_host_stack(true);
  moteur->set_hid_host(true);
  moteur->set_a2dp(true);
  moteur->set_test_tone(0);
  moteur->set_device_name("PortallOS");
  moteur->set_pair_seconds(12);
  moteur->set_show_reports(false);
  moteur->set_speaker_follows(true);
  for (const auto &r : firmware_rtl) moteur->add_realtek_firmware(r.rom, r.octets, r.n);
  moteur->set_report_hook([](uint8_t i, const InputDevice &d, const uint8_t *r, uint16_t n) { manettes::rapport(i, d, r, n); });
  xTaskCreate(tache, "bluetooth", 8192, nullptr, 8, nullptr);
}

void etat(Etat *e) {
  *e = {};
  if (!verrou) return;                           // not started yet
  xSemaphoreTake(verrou, portMAX_DELAY);
  *e = ici;
  xSemaphoreGive(verrou);
}
static void demande(Ordre::Quoi quoi, int place) {
  const Ordre o = {quoi, (uint8_t)place};
  xQueueSend(demandes, &o, 0);
}
void associe() { demande(Ordre::ASSOCIE, 0); }
void enceinte(int i) { demande(Ordre::ENCEINTE, i); }
void oublie_enceinte(int i) { demande(Ordre::OUBLIE_ENCEINTE, i); }
void oublie_manette(int i) {
  xSemaphoreTake(verrou, portMAX_DELAY);
  const uint8_t place = place_manette[i];
  xSemaphoreGive(verrou);
  demande(Ordre::OUBLIE_MANETTE, place);
}

void joue(const int16_t *trames, size_t n) { moteur->feed_audio((const uint8_t *)trames, (uint32_t)(n * 4)); }
bool enceinte_la() { return moteur && moteur->speaker_connected(); }
uint32_t attente() { return moteur->pcm_queued(); }
}  // namespace bluetooth
