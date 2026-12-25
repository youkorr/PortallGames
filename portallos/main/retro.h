// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// PortallRetro (../client/main.cpp, the very source of the app of Gil's Store), started from the home page.
#pragma once
#include <stdint.h>

namespace retro {
void prepare();
bool lance();                // false: it runs already
void quitte();               // asks it to end
bool tourne();
const char *version();
// Why it ended, for the bottom of the home page; empty when somebody closed it.
const char *mot();

// The fingers, read by the pages' task: the game's when `n` >= 0, kept from it when -1.
struct Doigt {
  int16_t x, y;
  uint8_t id;
};
void doigts(const Doigt *d, int n);

// Since the start: what came by the network, and the pictures shown.
uint32_t octets();
uint32_t images();
}  // namespace retro
