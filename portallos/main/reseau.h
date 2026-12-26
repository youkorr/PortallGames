// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The Wi-Fi, through the board's ESP32-C6.
#pragma once
#include <stdint.h>

namespace reseau {
// What the C6 receives into: buffers of its own, buffers it lends to the packets on their way to us, and how many
// packets of a group may wait there for a lost one.
struct Reception {
  uint8_t fixes, dynamiques, fenetre;
};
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
  Reception reception;       // in use
  bool d_essai;              // and not what the program was built with
};
// Returns at once; the joining goes on by itself, for ever. essai: until the next start, fenetre 0 for none.
void lance(const char *ssid, const char *secret, const Reception &essai);
void etat(Etat *e);
bool attend(uint32_t ms);    // for an address
void discret(bool oui);      // a game runs: the strength is not asked for, it is a question to the C6

// For the measuring bench (banc.h).
bool puissance(int dbm);     // the C6 sends at that at most, 2 to 20
void garde(int oui);         // what the C6 has no room for: 1 waits up to 1 s, 0 is dropped after 12 ms, -1 as usual
struct Envois {              // towards the C6, since the start
  uint32_t paquets, jetes, attendu_ms;
  bool gardes;               // garde()
};
Envois envois();
}  // namespace reseau
