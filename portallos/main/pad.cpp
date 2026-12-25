// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "pad.h"

enum { BUREAU = 0x01, SIMULATION = 0x02, BOUTON = 0x09, CONSOMMATEUR = 0x0C };

// What each numbered button is, by where it lies: A below, B right, X left, Y above.
static constexpr uint32_t A = PAPP_BTN_A, B = PAPP_BTN_B, X = PAPP_BTN_X, Y = PAPP_BTN_Y, L1 = PAPP_BTN_L1,
                          R1 = PAPP_BTN_R1, L2 = PAPP_BTN_L2, R2 = PAPP_BTN_R2, SE = PAPP_BTN_SELECT,
                          ST = PAPP_BTN_START, L3 = PAPP_BTN_L3, R3 = PAPP_BTN_R3, HO = PAPP_BTN_HOME,
                          MI = PAPP_BTN_MISC;
static constexpr uint32_t TABLES[5][16] = {
    /* ANDROID   */ {A, B, 0, X, Y, 0, L1, R1, L2, R2, SE, ST, HO, L3, R3, MI},
    /* SONY      */ {X, A, B, Y, L1, R1, L2, R2, SE, ST, L3, R3, HO, MI},
    /* NINTENDO  */ {A, B, X, Y, L1, R1, L2, R2, SE, ST, L3, R3, HO, MI},
    /* XBOX      */ {A, B, X, Y, L1, R1, SE, ST, L3, R3, HO},                   // its first Bluetooth firmware
    /* HUIT_BITS */ {B, A, 0, Y, X, 0, L1, R1, L2, R2, SE, ST, HO, L3, R3, MI}, // A is on the right
};

void Pad::branche(uint16_t vid, uint16_t pid) {
  *this = Pad();
  etat_.vid = vid;
  etat_.pid = pid;
  if (vid == 0x054C) genre_ = SONY;
  else if (vid == 0x057E) genre_ = NINTENDO;
  else if (vid == 0x045E && pid == 0x02E0) genre_ = XBOX;
  else if (vid == 0x2DC8) genre_ = HUIT_BITS;
}

static int32_t echelle(int32_t v, int32_t min, int32_t max, int32_t vers) {
  if (v < min) v = min;
  if (v > max) v = max;
  return (int32_t)(((int64_t)v - min) * vers / ((int64_t)max - min));
}

void Pad::champ(uint16_t page, uint16_t usage, int32_t v, int32_t min, int32_t max) {
  if (page == BOUTON) {
    if (usage < 1 || usage > 32) return;
    if (usage > nb_boutons_) nb_boutons_ = (uint8_t)usage;
    const uint32_t bit = 1u << (usage - 1);
    bas_ = v ? bas_ | bit : bas_ & ~bit;
    return;
  }
  if (page == BUREAU && usage >= 0x30 && usage <= 0x35) {
    // One byte that says 0..255 and declares it signed reads -1 at its end: some pads do.
    if (max <= min) return;
    const int i = usage - 0x30;
    axe_[i] = (int16_t)(echelle(v, min, max, 65535) - 32768);
    vus_ |= 1u << i;
    if (usage == 0x30) manche_ = true;
    return;
  }
  if (page == BUREAU && usage == 0x39) {
    static constexpr uint32_t H = PAPP_BTN_UP, D = PAPP_BTN_RIGHT, BA = PAPP_BTN_DOWN, G = PAPP_BTN_LEFT;
    static constexpr uint32_t huit[] = {H, H | D, D, D | BA, BA, BA | G, G, G | H};
    croix_ = 0;                                  // outside the range: at rest
    if (v >= min && v <= max) {
      const int n = v - min;
      if (max - min == 3) croix_ = huit[n * 2];  // four directions only
      else if (n < 8) croix_ = huit[n];
    }
    return;
  }
  uint32_t bit = 0;
  if (page == BUREAU) {
    switch (usage) {
      case 0x90: bit = PAPP_BTN_UP; break;
      case 0x91: bit = PAPP_BTN_DOWN; break;
      case 0x92: bit = PAPP_BTN_RIGHT; break;
      case 0x93: bit = PAPP_BTN_LEFT; break;
      case 0x85: autres_ = v ? autres_ | HO : autres_ & ~HO; return;     // System Main Menu: an Xbox pad's own button
      default: return;
    }
    fleches_ = v ? fleches_ | bit : fleches_ & ~bit;
    return;
  }
  if (page == SIMULATION && (usage == 0xC4 || usage == 0xC5)) {
    if (max <= min) return;
    (usage == 0xC4 ? gaz_ : frein_) = (uint16_t)echelle(v, min, max, 65535);
    pedales_ = true;
    return;
  }
  if (page == CONSOMMATEUR) {
    switch (usage) {
      case 0x223: bit = HO; break;               // AC Home
      case 0x224: bit = SE; break;               // AC Back
      case 0x0CD: bit = ST; break;               // Play/Pause: a Shield's third button
      default: return;
    }
    autres_ = v ? autres_ | bit : autres_ & ~bit;
  }
}

void Pad::fin() {
  enum { AX, AY, AZ, ARX, ARY, ARZ };
  const auto a = [&](int i) { return (vus_ >> i & 1) != 0; };
  const auto gachette = [&](int i) { return (uint16_t)((int)axe_[i] + 32768); };
  uint32_t b = croix_ | fleches_ | autres_;
  for (int i = 0; i < 16; i++)
    if (bas_ >> i & 1) b |= TABLES[genre_][i];
  uint16_t lt = 0, rt = 0;
  etat_.lx = a(AX) ? axe_[AX] : 0;
  etat_.ly = a(AY) ? axe_[AY] : 0;
  etat_.rx = etat_.ry = 0;
  if (a(AZ) && a(ARZ)) {                         // the right stick is Z and Rz, the triggers what remains
    etat_.rx = axe_[AZ];
    etat_.ry = axe_[ARZ];
    if (a(ARX) && a(ARY)) {
      lt = gachette(ARX);
      rt = gachette(ARY);
    }
  } else if (a(ARX) && a(ARY)) {
    etat_.rx = axe_[ARX];
    etat_.ry = axe_[ARY];
    if (a(AZ)) lt = gachette(AZ);
    if (a(ARZ)) rt = gachette(ARZ);
  }
  if (pedales_) {
    lt = frein_;
    rt = gaz_;
  }
  // The same trigger as a button and as a position, whichever the pad sends.
  if (lt > 20000) b |= L2;
  if (rt > 20000) b |= R2;
  if (b & L2 && !lt) lt = 65535;
  if (b & R2 && !rt) rt = 65535;
  etat_.lt = lt;
  etat_.rt = rt;
  etat_.buttons = b;
  etat_.connected = 1;
}
