// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "reglages.h"

#include <stdio.h>
#include <string.h>
#include "carte.h"
#include "esp_log.h"
#include "nvs.h"

namespace reglages {
static const char *TAG = "reglages";
static const char *ESPACE = "pos";               // Gil's launcher has its own names in the same memory: left alone
static Reglages connu;

static void octet(nvs_handle_t h, const char *nom, uint8_t *v) {
  uint8_t x;
  if (nvs_get_u8(h, nom, &x) == ESP_OK) *v = x;
}
static void oui(nvs_handle_t h, const char *nom, bool *v) {
  uint8_t x = *v;
  octet(h, nom, &x);
  *v = x != 0;
}
void lit(Reglages *r) {
  nvs_handle_t h;
  if (nvs_open(ESPACE, NVS_READONLY, &h) == ESP_OK) {
    octet(h, "lumiere", &r->luminosite);
    octet(h, "volume", &r->volume);
    oui(h, "auto", &r->auto_retro);
    oui(h, "mesures", &r->mesures);
    oui(h, "joue", &r->deja_joue);
    uint8_t force = 0;
    octet(h, "air_bitpool", &r->air.bitpool);
    octet(h, "air_mbit", &r->air.mbit);
    octet(h, "air_ecart", &r->air.ecart);
    octet(h, "air_force", &force);
    r->air.force = (int8_t)force;
    nvs_close(h);
  }
  if (r->luminosite < 10 || r->luminosite > 100) r->luminosite = 80;
  if (r->volume > 100) r->volume = 80;
  connu = *r;
}
void ecrit(const Reglages &r) {
  nvs_handle_t h;
  if (nvs_open(ESPACE, NVS_READWRITE, &h) != ESP_OK) return;
  bool change = false;
  const auto un = [&](const char *nom, uint8_t v, uint8_t avant) {
    if (v != avant) change |= nvs_set_u8(h, nom, v) == ESP_OK;
  };
  un("lumiere", r.luminosite, connu.luminosite);
  un("volume", r.volume, connu.volume);
  un("auto", r.auto_retro, connu.auto_retro);
  un("mesures", r.mesures, connu.mesures);
  un("joue", r.deja_joue, connu.deja_joue);
  un("air_bitpool", r.air.bitpool, connu.air.bitpool);
  un("air_mbit", r.air.mbit, connu.air.mbit);
  un("air_ecart", r.air.ecart, connu.air.ecart);
  un("air_force", (uint8_t)r.air.force, (uint8_t)connu.air.force);
  if (change) nvs_commit(h);
  nvs_close(h);
  connu = r;
}

static void coupe(char *vers, size_t place, const char *de) {
  const size_t n = strnlen(de, place - 1);
  memcpy(vers, de, n);
  vers[n] = 0;
}
static bool de_la_carte(Reglages *r) {
  if (carte_sd("/sd") != ESP_OK) return false;
  FILE *f = fopen("/sd/config/wifi.txt", "r");
  if (f) {
    char ligne[160];
    while (fgets(ligne, sizeof ligne, f)) {
      ligne[strcspn(ligne, "\r\n")] = 0;         // names may end with a space
      if (!strncmp(ligne, "ssid=", 5)) coupe(r->ssid, sizeof r->ssid, ligne + 5);
      else if (!strncmp(ligne, "password=", 9)) coupe(r->secret, sizeof r->secret, ligne + 9);
    }
    memset(ligne, 0, sizeof ligne);
    fclose(f);
  }
  carte_sd_range("/sd");
  return r->ssid[0] != 0;
}
void lit_reseau(Reglages *r) {
  Reglages vieux;
  nvs_handle_t h;
  const auto lit_nvs = [&](const char *espace, const char *nom, const char *secret) {
    if (nvs_open(espace, NVS_READONLY, &h) != ESP_OK) return;
    size_t a = sizeof vieux.ssid, b = sizeof vieux.secret;
    if (nvs_get_str(h, nom, vieux.ssid, &a) != ESP_OK) vieux.ssid[0] = 0;
    else if (nvs_get_str(h, secret, vieux.secret, &b) != ESP_OK) vieux.secret[0] = 0;
    nvs_close(h);
  };
  lit_nvs(ESPACE, "ssid", "secret");
  if (de_la_carte(r)) {
    ESP_LOGI(TAG, "Wi-Fi network from the memory card");
    if ((strcmp(r->ssid, vieux.ssid) || strcmp(r->secret, vieux.secret)) && nvs_open(ESPACE, NVS_READWRITE, &h) == ESP_OK) {
      nvs_set_str(h, "ssid", r->ssid);
      nvs_set_str(h, "secret", r->secret);
      nvs_commit(h);
      nvs_close(h);
    }
    return;
  }
  if (!vieux.ssid[0]) lit_nvs("net", "ssid", "pass");       // where older launchers kept it
  ESP_LOGI(TAG, "no network on the memory card, %s", vieux.ssid[0] ? "the last one known" : "none known");
  memcpy(r->ssid, vieux.ssid, sizeof r->ssid);
  memcpy(r->secret, vieux.secret, sizeof r->secret);
}
}  // namespace reglages
