// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// What survives a restart: the settings, and the Wi-Fi network read from the memory card.
#pragma once
#include <stdint.h>
#include "bluetooth.h"

struct Reglages {
  uint8_t luminosite = 80, volume = 80;          // percent
  bool auto_retro = false, mesures = false, deja_joue = false;
  bluetooth::Air air = {};                       // what a measure of the bench found best for the sound
  char ssid[33] = "", secret[65] = "";           // never in a log nor on the diagnostic page
};

namespace reglages {
void lit(Reglages *r);
void ecrit(const Reglages &r);                   // only what changed; not the Wi-Fi network
// The network of the memory card (/config/wifi.txt, where Gil's launcher keeps it); the last one known without a card.
// Before the Wi-Fi chip starts: both share a controller.
void lit_reseau(Reglages *r);
}  // namespace reglages
