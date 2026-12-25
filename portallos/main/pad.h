// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// One Bluetooth pad: the values its reports name (HID usages) in, sticks and buttons out.
// Plain C++: outils/essais.cpp presses the buttons on a PC.
#pragma once
#include <stdint.h>
#include "papp/papp.h"

class Pad {
 public:
  void branche(uint16_t vid, uint16_t pid);      // everything released
  void champ(uint16_t page, uint16_t usage, int32_t valeur, int32_t min, int32_t max);
  void fin();                                    // of one report: the state follows
  uint32_t boutons() const { return etat_.buttons; }
  const papp_gamepad_t &etat() const { return etat_; }
  // Something a pad has was seen: a remote or a keyboard is not one.
  bool vrai() const { return manche_ || nb_boutons_ >= 6; }
  uint16_t vid() const { return etat_.vid; }

 private:
  enum Genre : uint8_t { ANDROID, SONY, NINTENDO, XBOX, HUIT_BITS };
  papp_gamepad_t etat_{};
  Genre genre_ = ANDROID;
  int16_t axe_[6] = {};       // X Y Z Rx Ry Rz, -32768..32767
  uint8_t vus_ = 0;           // the axes this pad has
  uint32_t bas_ = 0;          // buttons, by HID number - 1
  uint32_t autres_ = 0;       // PAPP_BTN_* of the other pages
  uint32_t croix_ = 0;        // the hat
  uint32_t fleches_ = 0;      // four buttons instead of a hat
  uint16_t frein_ = 0, gaz_ = 0;
  bool pedales_ = false, manche_ = false;
  uint8_t nb_boutons_ = 0;
};
