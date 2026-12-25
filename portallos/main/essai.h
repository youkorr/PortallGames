// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// Does the Bluetooth sound slow the Wi-Fi down? The same game, measured with it, without it, twice each.
// Plain C++: outils/essais.cpp runs it with made-up figures.
#pragma once
#include <stdint.h>
#include "ui/pages.h"

struct Releve {
  uint32_t octets, images;   // since the start
  uint8_t coeur[2];          // percent, of the last second
  bool joue;                 // sound is on its way to the speaker
};

class Comparaison {
 public:
  void commence();
  void arrete() { etape_ = 0; }
  bool court() const { return etape_ > 0; }
  bool coupe() const { return court() && etape_ % 2 == 0; }        // the sound must be off now
  // Once a second while the game runs. False when it cannot go on: the speaker does not play.
  bool passe(const Releve &r);
  // What the pages show of it.
  void dit(Essai *e) const;

  static constexpr int ETAPES = 4, MESURE = 15, MISE = 3, PATIENCE = 25, MAX = 300;   // seconds

 private:
  struct Somme {
    float mbits, images, coeur[2];
    int n;
    Mesure moyenne() const;
  };
  void etape(int e);
  int etape_ = 0, depuis_ = 0, stable_ = 0, mesure_ = 0, total_ = 0;
  Releve avant_ = {};
  Somme somme_[2] = {};      // with, without
  bool fait_ = false;
  Mesure avec_ = {}, sans_ = {};
};
