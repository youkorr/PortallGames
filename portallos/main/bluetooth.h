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
uint32_t attente();                  // bytes not played yet

// For the measuring bench (banc.h). All of it back to LIBRE and zeros afterwards.
enum class Son : uint8_t { LIBRE, TENU, COUPE };       // as the game asks; it runs, on silence if need be; stopped at once
void regle_son(Son s);
// The sound's bitpool at most; packets of 2 or 3 Mbit/s only; hops this many MHz away from the Wi-Fi. 0: as usual.
struct Air {
  uint8_t bitpool, mbit, ecart;
};
void regle_air(const Air &a);
}  // namespace bluetooth
