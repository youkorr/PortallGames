// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// Two speed tests, and the screen leads both.
//
// Tower: how fast the Wi-Fi goes between it and this screen, without the Bluetooth sound, then with it if a speaker is
// there. The screen calls as PortallRetro does and Tower's PortallRetro comes to it (no address to type, no port open on
// Tower); it says PGT where the app says PG2, then asks for each measure. console/salon/speed.py is the other end.
//
// The Internet: the same three measures with a public server made for this. It gets nothing but empty bytes.
#pragma once
#include "ui/pages.h"

namespace debit {
void commence(bool internet);        // from the start; nothing while one runs
void arrete(bool attend = false);    // in a moment; attend: not back before it has let go of everything
bool court();
void etat(Debit *d);                 // what the page shows of it
}  // namespace debit
