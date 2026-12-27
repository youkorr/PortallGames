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
#include "radio.h"
#include "reseau.h"
#include "serial_dongle.h"
#include "usb_bluetooth.h"

namespace bluetooth {
using namespace esphome::usb_bluetooth;
static_assert(MAX_INPUTS <= MAX_MANETTES && MAX_SINKS <= MAX_ENCEINTES, "the pages show every device");

static UsbBluetooth *moteur;
static QueueHandle_t demandes;
static SemaphoreHandle_t verrou;
static Etat ici;
struct Ordre {
  enum Quoi : uint8_t { ASSOCIE, ENCEINTE, OUBLIE_ENCEINTE, OUBLIE_MANETTE, SON, AIR, MUET, LIEN, RAPPELLE } quoi;
  uint8_t place;             // SON: a Son; MUET: a Muet
  Air air;
};
static bool tenu;            // the sound runs whatever the game does
static Air choisi, voulu, mis;                   // for good, for now, and what the radio was told: the last two are the engine's task's
static uint8_t canal_mis;                        // the Wi-Fi's, when it was told to keep away from it
static Lien lien_lu;
static uint32_t liens_lus;
// The rows shown, and the engine's slot of each.
static uint8_t place_manette[MAX_MANETTES];

// "NAME (AA:BB:CC:DD:EE:FF) connected", or the address alone.
static void nom(char *vers, size_t n, const std::string &dit) {
  size_t fin = dit.rfind(" (");
  if (fin == std::string::npos) fin = dit.find(' ');
  strlcpy(vers, dit.substr(0, fin).c_str(), n);
}

static void regarde_cle(Etat &e) {
  using D = UsbBluetooth::DongleState;
  const UsbBluetooth::Dongle d = moteur->dongle();
  switch (d.state) {
    case D::NONE: e.cle = Cle::ABSENTE; break;
    case D::ASKING: e.cle = Cle::DEMARRE; break;
    case D::READY: e.cle = Cle::PRETE; break;
    case D::OTHER: e.cle = Cle::AUTRE; break;
    case D::STUCK: e.cle = Cle::BLOQUEE; break;
    case D::SILENT: e.cle = Cle::MUETTE; break;
    case D::WRONG_FIRMWARE: e.cle = Cle::PROGRAMME; break;
  }
  char s[sizeof d.name];
  if (d.serial && d.firmware[0]) snprintf(s, sizeof s, "ESP32 %u.%u.%u", d.firmware[0], d.firmware[1], d.firmware[2]);
  else strlcpy(s, d.name, sizeof s);
  if (s[0] && d.bluetooth) snprintf(e.cle_dite, sizeof e.cle_dite, "%.39s, Bluetooth %.12s", s, d.bluetooth);
  else if (d.bluetooth) snprintf(e.cle_dite, sizeof e.cle_dite, "Bluetooth %.12s", d.bluetooth);
  e.vid = d.vendor;
  e.pid = d.product;
  e.le = d.le;
  e.serie = d.serial;
  if (!d.serial) return;
  const SerialCounts c = serial_counts();
  e.trous = c.gaps;
  e.abimees = c.damaged;
  e.debords = c.overruns;
}

static void regarde() {
  Etat e = {};
  uint8_t places[MAX_MANETTES] = {};
  regarde_cle(e);
  const bool cle = moteur->dongle_there();
  e.joue = moteur->speaker_playing();
  e.recherche = (uint8_t)((moteur->scan_left_ms() + 999) / 1000);
  for (uint8_t i = 0; i < MAX_SINKS; i++) {
    const std::string s = moteur->describe_speaker(i);
    if (s == "none") break;                      // they are kept in a row
    Appareil &a = e.enceintes[e.nb_enceintes++];
    nom(a.nom, sizeof a.nom, s);
    a.choisi = s.find("not in use") == std::string::npos;
    a.la = cle && (s.find(") connected") != std::string::npos ||
                   (s.size() >= 27 && s.compare(17, 10, " connected") == 0));   // no name known
    a.batterie = -1;
  }
  for (uint8_t i = 0; i < MAX_INPUTS; i++) {
    const InputDevice &d = moteur->input_device(i);
    manettes::presence(i, d.used && d.open && cle, d.name);
    if (!d.used) continue;
    places[e.nb_manettes] = i;
    Appareil &a = e.manettes[e.nb_manettes++];
    if (d.name[0]) strlcpy(a.nom, d.name, sizeof a.nom);
    else snprintf(a.nom, sizeof a.nom, "%02X:%02X:%02X:%02X:%02X:%02X", d.addr[0], d.addr[1], d.addr[2], d.addr[3], d.addr[4], d.addr[5]);
    a.la = a.choisi = d.open && cle;
    a.batterie = d.battery;
  }
  xSemaphoreTake(verrou, portMAX_DELAY);
  ici = e;
  memcpy(place_manette, places, sizeof places);
  xSemaphoreGive(verrou);
}

// The radio is told what is wanted of it, and nothing it already knows: a dongle that comes and a link that opens know
// nothing yet.
static void suit_l_air() {
  uint8_t adresse[6];
  const bool cle = moteur->dongle().state == UsbBluetooth::DongleState::READY;
  if (!cle) mis.ecart = 0, mis.force = 0;
  if (!moteur->speaker_address(adresse)) mis.mbit = 0;
  else if (mis.mbit != voulu.mbit) radio_packets(adresse, mis.mbit = voulu.mbit);
  if (mis.bitpool != voulu.bitpool) radio_bitpool(mis.bitpool = voulu.bitpool, moteur->speaker_playing());
  if (!cle) return;
  if (mis.force != voulu.force) moteur->limit_power(mis.force = voulu.force);
  reseau::Etat w;
  reseau::etat(&w);
  if (mis.ecart != voulu.ecart || (voulu.ecart && canal_mis != w.canal)) radio_avoid(canal_mis = w.canal, mis.ecart = voulu.ecart);
}
static void regarde_lien() {
  static constexpr int16_t RIEN = Lien::INCONNU;
  static_assert(RIEN == UsbBluetooth::SpeakerLink::UNKNOWN);
  UsbBluetooth::SpeakerLink l;
  UsbBluetooth::Power p;
  Lien x = {moteur->speaker_link(&l), RIEN, RIEN, l.power, l.quality, l.rssi, l.channels};
  if (moteur->power(&p)) x.depart = p.first, x.maxi = p.most;
  xSemaphoreTake(verrou, portMAX_DELAY);
  lien_lu = x;
  liens_lus++;
  xSemaphoreGive(verrou);
}
static void fais(const Ordre &o) {
  switch (o.quoi) {
    case Ordre::ASSOCIE: moteur->pair(); break;
    case Ordre::ENCEINTE: moteur->use_speaker(o.place); break;
    case Ordre::OUBLIE_ENCEINTE: moteur->forget_speaker_slot(o.place); break;
    case Ordre::OUBLIE_MANETTE: moteur->forget_input(o.place); break;
    case Ordre::SON:
      tenu = (Son)o.place == Son::TENU;
      if ((Son)o.place == Son::COUPE) moteur->rest();
      break;
    case Ordre::AIR: voulu = o.air; break;
    case Ordre::MUET: moteur->set_silent((UsbBluetooth::Silent)o.place); break;
    case Ordre::LIEN: regarde_lien(); break;
    case Ordre::RAPPELLE: moteur->call_speaker_again(); break;
  }
}
static void tache(void *) {
  moteur->setup();
  for (uint32_t tour = 0;; tour++) {
    moteur->loop();
    Ordre o;
    while (xQueueReceive(demandes, &o, 0)) {
      fais(o);
      if (o.quoi == Ordre::AIR) suit_l_air();
      tour = 0;
    }
    if (tenu) moteur->note_waiting_to_play();
    if (tour % 20 == 0) suit_l_air();            // ten times: a link starts at the strength the dongle has by then
    if (tour % 50 == 0) regarde();               // four times a second
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

void lance(bool coupe) {
  manettes::lance();
  demandes = xQueueCreate(8, sizeof(Ordre));
  verrou = xSemaphoreCreateMutex();
  voulu = choisi;
  if (coupe) {
    ici.cle = Cle::COUPEE;
    return;
  }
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
  xTaskCreatePinnedToCore(tache, "bluetooth", 8192, nullptr, 8, nullptr, 1);  // and the USB's interrupt with it, as in Portall
}

void etat(Etat *e) {
  *e = {};
  if (!verrou) return;                           // not started yet
  xSemaphoreTake(verrou, portMAX_DELAY);
  *e = ici;
  xSemaphoreGive(verrou);
}
static void demande(Ordre::Quoi quoi, int place) {
  const Ordre o = {quoi, (uint8_t)place, {}};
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

void joue(const int16_t *trames, size_t n) {
  if (moteur) moteur->feed_audio((const uint8_t *)trames, (uint32_t)(n * 4));
}
bool enceinte_la() { return moteur && moteur->speaker_connected(); }
Attente attente() {
  if (!moteur) return {};
  return {moteur->pcm_queued(), moteur->reserve().aim(), moteur->reserve().breaks()};
}

void regle_son(Son s) { demande(Ordre::SON, (int)s); }
void regle_air(const Air &a) {
  const Ordre o = {Ordre::AIR, 0, a};
  xQueueSend(demandes, &o, 0);
}
void choisit(const Air &a) {
  choisi = a;
  if (demandes) regle_air(a);                    // before the start, lance() takes it
}
Air choix() { return choisi; }
void regle_muet(Muet m) {
  static_assert((uint8_t)Muet::USB == (uint8_t)UsbBluetooth::Silent::USB_WORKS && (uint8_t)Muet::TOUT == (uint8_t)UsbBluetooth::Silent::ALL);
  demande(Ordre::MUET, (int)m);
}
Trafic trafic() {
  if (!moteur) return {};
  const UsbBluetooth::Traffic t = moteur->traffic();
  return {t.usb, t.air};
}
bool lien(Lien *l) {
  xSemaphoreTake(verrou, portMAX_DELAY);
  const uint32_t avant = liens_lus;
  xSemaphoreGive(verrou);
  demande(Ordre::LIEN, 0);
  for (int i = 0; i < 100; i++) {
    vTaskDelay(pdMS_TO_TICKS(50));
    xSemaphoreTake(verrou, portMAX_DELAY);
    const bool vu = liens_lus != avant;
    if (vu) *l = lien_lu;
    xSemaphoreGive(verrou);
    if (vu) return true;
  }
  return false;
}
void rappelle() { demande(Ordre::RAPPELLE, 0); }
}  // namespace bluetooth
