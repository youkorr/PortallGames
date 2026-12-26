// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// A measuring bench on the screen: how fast the Wi-Fi goes with and without the Bluetooth sound, and with what can be
// set on either. downloads/PortallOS-debit.sh drives it from Tower: port 5030, one line asked and one answered on each
// connection.
//
// It listens only while « Mesures pendant le jeu » is on and no game runs. It says nothing private, keeps nothing on
// the flash but what "choisi" chooses, and puts everything back when it is told "fin", when a game opens, or after a
// minute without a word.
//
//   etat               version, channel, buffers, dongle, speaker, what was sent to the C6
//   son 0|1            stops the sound at once, or holds it, on silence
//   air B M E P        the sound's bitpool at most, packets of M Mbit/s only, hops E MHz away from the Wi-Fi, a dongle that
//                      sends at P dBm at most; 0: as usual
//   muet 0|1|2         the sound is made and the radio sends none of it: 1, the USB carries as much all the same; 2, nothing
//   lien               what the dongle says of its strength and of the speaker's link; 999: not a word
//   rappelle           hangs the speaker up and waits until it is back
//   choisi B M E P     air, for good
//   garde 0|1          what the C6 has no room for: dropped after 12 ms, or waits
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
bool choix();                                    // "choisi" was told: bluetooth::choix() is to be kept
}  // namespace banc
