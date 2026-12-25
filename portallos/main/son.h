// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The game's sound, to the Bluetooth speaker.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace son {
void ecrit(const int16_t *trames, size_t n, unsigned rate);      // stereo, from one thread; never waits
void volume(int pct);
void coupe(bool oui);        // the quiet half of the comparison: nothing is sent to the speaker
}  // namespace son
