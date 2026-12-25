// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// What the launcher knows of itself, readable from the home network: http://<address>/etat and /journal.
// Nothing can be changed there, and no secret is in it: the network's name and password and the screen's own number
// are crossed out of the journal.
#pragma once
#include <stdint.h>
#include "ui/pages.h"

namespace etat {
void journal();                                  // from now on, the last lines of the log are kept
void cache(const char *secret);                  // never to be read there
void lance();
void coeurs(uint8_t pct[2]);                     // how busy since the last call
void note(const Modele &m, float mbits, float images);
}  // namespace etat
