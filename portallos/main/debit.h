// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// How fast the Wi-Fi goes between Tower and this screen: without the Bluetooth sound, then with it if a speaker is there.
//
// The screen leads. It calls as PortallRetro does and Tower's PortallRetro comes to it (no address to type, no port open
// on Tower); it says PGT where the app says PG2, then asks for each measure. console/salon/speed.py is the other end.
#pragma once
#include "ui/pages.h"

namespace debit {
void commence();                     // from the start; nothing while one runs
void arrete(bool attend = false);    // in a moment; attend: not back before it has let go of everything
bool court();
void etat(Debit *d);                 // what the page shows of it
}  // namespace debit
