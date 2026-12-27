// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// Portall's Bluetooth engine (components/usb_bluetooth) on the dongle in the board's USB socket, in a task of its own.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include "ui/pages.h"

namespace bluetooth {
void lance(bool coupe);              // coupe: without it, this time
// What the pages show of it.
struct Etat {
  Cle cle;
  char cle_dite[64];
  bool joue;                         // sound is on its way to the speaker
  uint8_t recherche;
  Appareil enceintes[MAX_ENCEINTES], manettes[MAX_MANETTES];
  uint8_t nb_enceintes, nb_manettes;
  // Of the dongle, for whoever looks for a fault.
  uint16_t vid, pid;
  bool le, serie;                    // it has Bluetooth LE; an ESP32 behind a USB-serial chip
  uint32_t trous, abimees, debords;  // on the serial line: losses made good, frames damaged, times it ran over
};
void etat(Etat *e);

// Asked here, done in the engine's task.
void associe();
void enceinte(int i);                // the sound goes to this one
void oublie_enceinte(int i);
void oublie_manette(int i);

// 44.1 kHz stereo, for the speaker.
void joue(const int16_t *trames, size_t n);
bool enceinte_la();
struct Attente {
  uint32_t la, voulu;                // bytes not played yet, and how many there should be
  uint32_t coupures;                 // times there were none while a sound played, since the start
};
Attente attente();

// The sound's bitpool at most; packets of 2 or 3 Mbit/s only; hops this many MHz away from the Wi-Fi; a dongle that
// sends at this many dBm at most, if it lets itself be told (a CSR's). 0: as usual.
struct Air {
  uint8_t bitpool, mbit, ecart;
  int8_t force;
  bool operator==(const Air &o) const { return bitpool == o.bitpool && mbit == o.mbit && ecart == o.ecart && force == o.force; }
};
void choisit(const Air &a);          // from now on, whatever dongle or speaker comes
Air choix();

// For the measuring bench (banc.h). All of it back to LIBRE, choix() and NON afterwards.
enum class Son : uint8_t { LIBRE, TENU, COUPE };       // as the game asks; it runs, on silence if need be; stopped at once
void regle_son(Son s);
void regle_air(const Air &a);
// The sound is made and the radio sends none of it: the USB carries as much all the same, or nothing.
enum class Muet : uint8_t { NON, USB, TOUT };
void regle_muet(Muet m);
struct Trafic {
  uint32_t usb, radio;               // bytes given to the dongle since the start; of those, the ones it sends
};
Trafic trafic();
// What the dongle says of itself and of the speaker's link: dBm, 0 to 255, dB, channels of 79. INCONNU: not a word.
struct Lien {
  static constexpr int16_t INCONNU = 999;
  bool la;                           // a speaker is connected
  int16_t depart, maxi, puissance, qualite, rssi, canaux;
};
bool lien(Lien *l);                  // some tenths of a second; false: no answer from the engine
void rappelle();                     // hangs the speaker up; it is called back two seconds later
}  // namespace bluetooth
