// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The Bluetooth pads: players for the game, keys for the launcher's pages.
#pragma once
#include <stdint.h>
#include "papp/papp.h"
#include "ui/pages.h"
#include "usb_bluetooth.h"

namespace manettes {
void lance();
// From the Bluetooth task.
void rapport(uint8_t place, const esphome::usb_bluetooth::InputDevice &d, const uint8_t *r, uint16_t n);
void presence(uint8_t place, bool la, const char *nom);

// ── For the game ──────────────────────────────────────────────────────────
bool joueur(int i, papp_gamepad_t *p);           // 0..3, in the order they came
void garde(bool oui);        // the launcher keeps them: the game sees them at rest, until every button is up again

// ── For the pages ─────────────────────────────────────────────────────────
bool touche(Touche *k);      // the next key, held directions repeat; false: none
bool maison();               // the pad's central button, or Select and Start held: once
int nombre();                // connected
}  // namespace manettes
