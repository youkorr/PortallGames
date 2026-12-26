// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// A measuring bench on the screen: how fast the Wi-Fi goes with and without the Bluetooth sound, and with what can be
// set on either. downloads/PortallOS-debit.sh drives it from Tower: port 5030, one line asked and one answered on each
// connection.
//
// It listens only while « Mesures pendant le jeu » is on and no game runs. It says nothing private, keeps nothing on
// the flash, and puts everything back when it is told "fin", when a game opens, or after a minute without a word.
//
//   etat               version, channel, buffers, dongle, speaker, what was sent to the C6
//   son 0|1            stops the sound at once, or holds it, on silence
//   air B M E          the sound's bitpool at most, packets of M Mbit/s only, hops E MHz away from the Wi-Fi; 0: as usual
//   garde 0|1          what the C6 has no room for waits, instead of being dropped after 12 ms
//   dbm N              the C6 sends at N dBm at most
//   recois MS          counts what follows, for that long after a first second
//   envoie MS          sends for that long
//   wifi F D W         restarts with F fixed and D dynamic buffers in the C6 and a window of W, until the next restart
//   fin                everything as usual
#pragma once
#include <stddef.h>
#include "reseau.h"

namespace banc {
// What "wifi" asked for before the restart: once. fenetre 0: nothing.
reseau::Reception reception();
void lance();
void permet(bool oui);                           // it may listen, now
bool mot(char *vers, size_t place);              // something new for whoever looks at the screen
bool redemarrage();                              // it asks for one
}  // namespace banc
