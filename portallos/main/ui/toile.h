// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// Drawing for the launcher's own pages: a 32-bit picture (0xRRGGBB a pixel)
// with smooth shapes and text. Plain C++, so outils/apercu.cpp draws the same
// pages on a PC.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include "polices.h"

struct Zone {
  int x, y, w, h;
  bool vide() const { return w <= 0 || h <= 0; }
  bool contient(int px, int py) const { return px >= x && py >= y && px < x + w && py < y + h; }
  Zone plus(int m) const { return {x - m, y - m, w + 2 * m, h + 2 * m}; }
  Zone avec(const Zone &o) const;      // the smallest zone that holds both
  Zone dans(const Zone &o) const;      // what both have in common
};

// 0xAARRGGBB: AA is the opacity.
using Couleur = uint32_t;
constexpr Couleur teinte(uint32_t rgb, unsigned a = 255) { return (rgb & 0xffffff) | a << 24; }

struct Toile {
  uint32_t *px;
  int w, h, pas;       // pas: pixels from a row to the next
  Zone vue;            // nothing is drawn outside

  void ouvre(uint32_t *pixels, int largeur, int hauteur) {
    px = pixels;
    w = pas = largeur;
    h = hauteur;
    vue = {0, 0, w, h};
  }
  void limite(const Zone &z) { vue = z.dans({0, 0, w, h}); }

  void plein(const Zone &z, Couleur c);
  // From haut (top) to bas (bottom); same two colours: plain.
  void degrade(const Zone &z, Couleur haut, Couleur bas);
  void carte(const Zone &z, float rayon, Couleur haut, Couleur bas);
  void carte(const Zone &z, float rayon, Couleur c) { carte(z, rayon, c, c); }
  void contour(const Zone &z, float rayon, float trait, Couleur c);  // inside z
  // Around z, fading over `portee` pixels: a shadow, or the light of the focus.
  void halo(const Zone &z, float rayon, float portee, Couleur c, int dy = 0);
  void disque(float cx, float cy, float r, Couleur c);
  // Angles in degrees, 0 = right, clockwise on the screen; round ends.
  void arc(float cx, float cy, float r, float trait, float de, float a, Couleur c);
  void trait(float x0, float y0, float x1, float y1, float epais, Couleur c);
  void triangle(float x0, float y0, float x1, float y1, float x2, float y2, float rond, Couleur c);
  // A picture in the same format, with rounded corners.
  void image(const uint32_t *src, int sw, int sh, int x, int y, float rayon);

  // y is the baseline. Returns the width. max > 0: cut with "…" beyond.
  int texte(const Police &f, int x, int y, const char *s, Couleur c, int max = 0);
  static int largeur(const Police &f, const char *s);
  int texte_centre(const Police &f, int cx, int y, const char *s, Couleur c, int max = 0);
  int texte_droite(const Police &f, int xd, int y, const char *s, Couleur c, int max = 0);
  // Several lines, cut at spaces. Returns the number of lines.
  int paragraphe(const Police &f, int x, int y, int max, int interligne, const char *s, Couleur c);

 private:
  void mele(int x, int y, uint32_t rgb, unsigned a);     // a 0..256
};
