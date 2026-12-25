// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include <cstdio>
#include "esp_log.h"
#include "esp_timer.h"
#include "esphome/core/hal.h"
#include "esphome/core/preferences.h"
#include "nvs.h"

namespace esphome {
static ESPPreferences les_miennes;
ESPPreferences *global_preferences = &les_miennes;

uint32_t millis() { return (uint32_t) (esp_timer_get_time() / 1000); }

static constexpr const char *ESPACE = "pos_bt";
static void nom(uint32_t cle, char *n) { snprintf(n, 9, "%08x", (unsigned) cle); }

bool ESPPreferenceObject::lit(uint32_t cle, void *v, size_t n) {
  nvs_handle_t h;
  if (nvs_open(ESPACE, NVS_READONLY, &h) != ESP_OK)
    return false;
  char k[9];
  nom(cle, k);
  size_t m = 0;
  const bool ok = nvs_get_blob(h, k, nullptr, &m) == ESP_OK && m == n && nvs_get_blob(h, k, v, &m) == ESP_OK;
  nvs_close(h);
  return ok;
}
bool ESPPreferenceObject::ecrit(uint32_t cle, const void *v, size_t n) {
  nvs_handle_t h;
  if (nvs_open(ESPACE, NVS_READWRITE, &h) != ESP_OK)
    return false;
  char k[9];
  nom(cle, k);
  const bool ok = nvs_set_blob(h, k, v, n) == ESP_OK && nvs_commit(h) == ESP_OK;
  nvs_close(h);
  if (!ok)
    ESP_LOGW("esphome", "a Bluetooth record was not kept");
  return ok;
}
}  // namespace esphome
