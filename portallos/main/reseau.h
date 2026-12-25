// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The Wi-Fi, through the board's ESP32-C6.
#pragma once
#include <stdint.h>

namespace reseau {
struct Etat {
  bool lance;                // lance() was called
  bool puce;                 // the C6 answers
  bool connu;                // there is a network to join
  bool connecte;
  int8_t rssi;               // dBm, of the last time it was asked
  uint8_t canal;
  uint8_t mac[6], ip[4], masque[4], passerelle[4];
  char ssid[33], ip_dite[16];
  uint32_t coupures;         // since the start
  uint8_t raison;            // of the last one
};
// Returns at once; the joining goes on by itself, for ever.
void lance(const char *ssid, const char *secret);
void etat(Etat *e);
bool attend(uint32_t ms);    // for an address
void discret(bool oui);      // a game runs: the strength is not asked for, it is a question to the C6
}  // namespace reseau
