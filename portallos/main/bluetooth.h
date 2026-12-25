// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// Portall's Bluetooth engine (components/usb_bluetooth) on the board's USB dongle, in a task of its own.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include "ui/pages.h"

namespace bluetooth {
void lance();
// What the pages show of it.
struct Etat {
  bool dongle, joue;                 // joue: sound is on its way to the speaker
  uint8_t recherche;
  Appareil enceintes[MAX_ENCEINTES], manettes[MAX_MANETTES];
  uint8_t nb_enceintes, nb_manettes;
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
}  // namespace bluetooth
