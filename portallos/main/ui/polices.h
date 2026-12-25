// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The launcher's fonts (polices.cpp, made by outils/polices.py).
#pragma once
#include <stdint.h>

struct Glyphe {
  uint16_t code;       // Unicode
  uint32_t debut;      // first byte in bits: 4 bits a pixel, each row starts on a byte
  uint16_t avance;     // 1/16 px
  int8_t x, y;         // of the bitmap, from the pen on the baseline
  uint8_t w, h;
};
struct Paire {
  uint32_t cle;        // left << 16 | right
  int8_t ecart;        // 1/16 px
};
struct Police {
  const Glyphe *glyphes;
  uint16_t nombre;
  const uint8_t *bits;
  const Paire *paires;
  uint16_t nombre_paires;
  uint8_t haut, bas;   // above and below the baseline
};

extern const Police police_geante;   // digits only
extern const Police police_titre, police_grande, police_forte, police_texte, police_petite;
