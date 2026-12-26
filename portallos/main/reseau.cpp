// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "reseau.h"

#include <stdio.h>
#include <string.h>
#include "esp_event.h"
#include "esp_hosted.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"
extern "C" {                         // its header does not say so
#include "esp_hosted_transport_config.h"
// tiers/correctifs/0002
extern volatile int pos_tx_keep;
void pos_tx_stats(uint32_t out[8]);
}

namespace reseau {
static const char *TAG = "reseau";
static constexpr EventBits_t ADRESSE = 1, PERDU = 2;
static EventGroupHandle_t signaux;
static portMUX_TYPE tour = portMUX_INITIALIZER_UNLOCKED;
static Etat ici;
static char le_ssid[33], le_secret[65];
static Reception essai;
static esp_netif_t *sta;
static bool levee;
static volatile bool en_silence;
// esp_hosted 3.1.0 drops what the C6 has no room for; Espressif's next version makes it wait, and so do we.
#ifdef CONFIG_PORTALL_P4_RX_ENGINE
static constexpr int GARDE = 1;
#else                                // sdkconfig.portall: the driver as it is in Portall
static constexpr int GARDE = 0;
#endif

// Some C6 firmware says twice that the station started; the default handler would then add the interface twice.
static void au_depart(void *, esp_event_base_t base, int32_t id, void *) {
  if (id == WIFI_EVENT_STA_STOP) {
    levee = false;
    return;
  }
  if (levee && sta) esp_netif_action_stop(sta, base, WIFI_EVENT_STA_STOP, nullptr);
  levee = true;
}
static void evenement(void *, esp_event_base_t base, int32_t id, void *d) {
  if (base == WIFI_EVENT && id == WIFI_EVENT_STA_CONNECTED) {
    const auto *e = (const wifi_event_sta_connected_t *)d;
    ESP_LOGI(TAG, "joined on channel %d", e->channel);
    portENTER_CRITICAL(&tour);
    ici.canal = e->channel;
    portEXIT_CRITICAL(&tour);
  } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
    const auto *e = (const wifi_event_sta_disconnected_t *)d;
    ESP_LOGW(TAG, "left the network, reason %d, %d dBm", e->reason, e->rssi);
    portENTER_CRITICAL(&tour);
    if (ici.connecte) ici.coupures++;
    ici.connecte = false;
    ici.raison = e->reason;
    memset(ici.ip, 0, 4);
    ici.ip_dite[0] = 0;
    portEXIT_CRITICAL(&tour);
    xEventGroupClearBits(signaux, ADRESSE);
    xEventGroupSetBits(signaux, PERDU);
  } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
    const esp_netif_ip_info_t &i = ((const ip_event_got_ip_t *)d)->ip_info;
    portENTER_CRITICAL(&tour);
    ici.connecte = true;
    memcpy(ici.ip, &i.ip.addr, 4);
    memcpy(ici.masque, &i.netmask.addr, 4);
    memcpy(ici.passerelle, &i.gw.addr, 4);
    portEXIT_CRITICAL(&tour);
    char s[16];
    snprintf(s, sizeof s, IPSTR, IP2STR(&i.ip));
    portENTER_CRITICAL(&tour);
    memcpy(ici.ip_dite, s, sizeof s);
    portEXIT_CRITICAL(&tour);
    ESP_LOGI(TAG, "address %s", s);
    xEventGroupSetBits(signaux, ADRESSE);
    static bool heure;
    if (!heure) {
      heure = true;
      esp_sntp_config_t c = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
      esp_netif_sntp_init(&c);
    }
  }
}

static bool puce() {
  struct eh_host_sdio_config c = eh_host_get_default_sdio_config();
  c.slot = 1;
  c.bus_width = 4;
  c.clock_freq_khz = 40000;
  c.pin_clk.pin = 18;
  c.pin_cmd.pin = 19;
  c.pin_d0.pin = 14;
  c.pin_d1.pin = 15;
  c.pin_d2.pin = 16;
  c.pin_d3.pin = 17;
  c.pin_reset.pin = 54;
  if (eh_host_sdio_set_config(&c) != EH_HOST_TRANSPORT_RC_OK) ESP_LOGE(TAG, "wiring refused: the build's is kept");
  return esp_hosted_init() == 0 && esp_hosted_connect_to_slave() == 0;
}
static esp_err_t monte() {
  esp_err_t err = esp_netif_init();
  if (err == ESP_OK) err = esp_event_loop_create_default();
  if (err == ESP_ERR_INVALID_STATE) err = ESP_OK;
  if (err != ESP_OK) return err;
  esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_START, au_depart, nullptr);       // before the default ones
  esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_STOP, au_depart, nullptr);
  sta = esp_netif_create_default_wifi_sta();
  // This goes to the C6, which sets its Wi-Fi up with it.
  wifi_init_config_t ci = WIFI_INIT_CONFIG_DEFAULT();
  Reception r = {(uint8_t)ci.static_rx_buf_num, (uint8_t)ci.dynamic_rx_buf_num, (uint8_t)ci.rx_ba_win};
  bool d_essai = false;
  if (essai.fenetre) {
    wifi_init_config_t ce = ci;
    ce.static_rx_buf_num = essai.fixes;
    ce.dynamic_rx_buf_num = essai.dynamiques;
    ce.rx_ba_win = essai.fenetre;
    d_essai = (err = esp_wifi_init(&ce)) == ESP_OK;
    if (d_essai) r = essai;
    else ESP_LOGW(TAG, "buffers on trial refused: %s", esp_err_to_name(err));
  }
  if (!d_essai && (err = esp_wifi_init(&ci)) != ESP_OK) return err;
  ESP_LOGI(TAG, "receiving into %d + %d buffers, %d packets at most behind a lost one", r.fixes, r.dynamiques, r.fenetre);
  portENTER_CRITICAL(&tour);
  ici.reception = r;
  ici.d_essai = d_essai;
  portEXIT_CRITICAL(&tour);
  esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, evenement, nullptr);
  esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, evenement, nullptr);
  esp_wifi_set_storage(WIFI_STORAGE_RAM);
  if ((err = esp_wifi_set_mode(WIFI_MODE_STA)) != ESP_OK) return err;
  wifi_config_t c = {};
  memcpy(c.sta.ssid, le_ssid, strnlen(le_ssid, sizeof c.sta.ssid));
  memcpy(c.sta.password, le_secret, strnlen(le_secret, sizeof c.sta.password));
  c.sta.scan_method = WIFI_ALL_CHANNEL_SCAN;
  c.sta.sort_method = WIFI_CONNECT_AP_BY_SIGNAL;
  if (le_ssid[0] && (err = esp_wifi_set_config(WIFI_IF_STA, &c)) != ESP_OK) return err;
  if ((err = esp_wifi_start()) != ESP_OK) return err;
  esp_wifi_set_ps(WIFI_PS_NONE);
  uint8_t mac[6] = {};
  esp_wifi_get_mac(WIFI_IF_STA, mac);
  portENTER_CRITICAL(&tour);
  memcpy(ici.mac, mac, 6);
  ici.puce = true;
  portEXIT_CRITICAL(&tour);
  return ESP_OK;
}

static void force() {              // of the signal
  wifi_ap_record_t a;
  if (esp_wifi_sta_get_ap_info(&a) != ESP_OK) return;
  portENTER_CRITICAL(&tour);
  ici.rssi = a.rssi;
  ici.canal = a.primary;
  portEXIT_CRITICAL(&tour);
}
static void tache(void *) {
  if (!puce()) {
    ESP_LOGE(TAG, "the Wi-Fi chip does not answer");
    vTaskDelete(nullptr);
  }
  const esp_err_t err = monte();
  if (err != ESP_OK) {
    ESP_LOGE(TAG, "no Wi-Fi (%s)", esp_err_to_name(err));
    vTaskDelete(nullptr);
  }
  if (!le_ssid[0]) vTaskDelete(nullptr);
  for (int essai = 0;;) {
    xEventGroupClearBits(signaux, PERDU);
    esp_wifi_connect();
    // An address within 20 s, or once more.
    EventBits_t b = xEventGroupWaitBits(signaux, ADRESSE | PERDU, pdFALSE, pdFALSE, pdMS_TO_TICKS(20000));
    if (b & ADRESSE) {
      essai = 0;
      do {
        if (!en_silence) force();
      } while (!(xEventGroupWaitBits(signaux, PERDU, pdFALSE, pdFALSE, pdMS_TO_TICKS(5000)) & PERDU));
    } else if (!(b & PERDU)) {
      esp_wifi_disconnect();
    }
    vTaskDelay(pdMS_TO_TICKS(++essai < 5 ? 1500 : 15000));
  }
}

void lance(const char *ssid, const char *secret, const Reception &e) {
  signaux = xEventGroupCreate();
  garde(-1);
  essai = e;
  strlcpy(le_ssid, ssid, sizeof le_ssid);
  strlcpy(le_secret, secret, sizeof le_secret);
  strlcpy(ici.ssid, ssid, sizeof ici.ssid);
  ici.connu = ssid[0] != 0;
  ici.lance = true;
  xTaskCreate(tache, "reseau", 6144, nullptr, 7, nullptr);
}
void etat(Etat *e) {
  portENTER_CRITICAL(&tour);
  *e = ici;
  portEXIT_CRITICAL(&tour);
}
bool attend(uint32_t ms) {
  return (xEventGroupWaitBits(signaux, ADRESSE, pdFALSE, pdFALSE, pdMS_TO_TICKS(ms)) & ADRESSE) != 0;
}
void discret(bool oui) { en_silence = oui; }

bool puissance(int dbm) { return esp_wifi_set_max_tx_power((int8_t)(dbm * 4)) == ESP_OK; }
void garde(int oui) { pos_tx_keep = oui < 0 ? GARDE : oui; }
Envois envois() {
  uint32_t s[8];
  pos_tx_stats(s);
  return {s[2], s[7], s[4], pos_tx_keep != 0};
}
}  // namespace reseau
