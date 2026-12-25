// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "image.h"

namespace image {

// BT.601, 0..255 both ways, as the JPEG engine's own pictures.
static inline unsigned clarte(unsigned r, unsigned g, unsigned b) { return (77 * r + 150 * g + 29 * b + 128) >> 8; }
static inline unsigned borne(int v) { return v > 255 ? 255u : (unsigned)v; }
// The colour of two neighbours: r, g and b are their sums.
static inline unsigned bleu(int r, int g, int b) { return borne((-43 * r - 85 * g + 128 * b + 256 + (128 << 9)) >> 9); }
static inline unsigned rouge(int r, int g, int b) { return borne((128 * r - 107 * g - 21 * b + 256 + (128 << 9)) >> 9); }

static inline uint32_t paire(unsigned r0, unsigned g0, unsigned b0, unsigned r1, unsigned g1, unsigned b1) {
  const int r = (int)(r0 + r1), g = (int)(g0 + g1), b = (int)(b0 + b1);
  return bleu(r, g, b) | clarte(r0, g0, b0) << 8 | rouge(r, g, b) << 16 | clarte(r1, g1, b1) << 24;
}

struct Rgb888 {
  using Pixel = uint32_t;
  static void lit(Pixel p, unsigned &r, unsigned &g, unsigned &b) {
    r = p >> 16 & 255;
    g = p >> 8 & 255;
    b = p & 255;
  }
  static unsigned en565(Pixel p) { return (p >> 8 & 0xf800) | (p >> 5 & 0x07e0) | (p >> 3 & 0x1f); }
};
struct Rgb565 {
  using Pixel = uint16_t;
  static void lit(Pixel p, unsigned &r, unsigned &g, unsigned &b) {
    const unsigned r5 = p >> 11, g6 = p >> 5 & 63, b5 = p & 31;
    r = r5 << 3 | r5 >> 2;
    g = g6 << 2 | g6 >> 4;
    b = b5 << 3 | b5 >> 2;
  }
  static unsigned en565(Pixel p) { return p; }
};

template <class F>
static void tourne(const typename F::Pixel *src, int pas, int x, int y, int w, int h, uint8_t *dst, int rang0,
                   bool yuv) {
  for (int j = 0; j < h; j++) {
    const typename F::Pixel *s = src + (y + j) * pas + x + w;            // from the right: the panel's first pixel
    uint32_t *d = (uint32_t *)dst + ((HAUTEUR_PANNEAU - 1 - y - j - rang0) * LARGEUR_PANNEAU + LARGEUR_PANNEAU - x - w) / 2;
    if (yuv) {
      typename F::Pixel av0 = 0, av1 = 0;
      uint32_t avant = 0;
      bool connu = false;            // flat areas: the pair before again
      for (int i = 0; i < w; i += 2) {
        const typename F::Pixel p0 = *--s, p1 = *--s;
        if (!connu || p0 != av0 || p1 != av1) {
          unsigned r0, g0, b0, r1, g1, b1;
          F::lit(p0, r0, g0, b0);
          F::lit(p1, r1, g1, b1);
          avant = paire(r0, g0, b0, r1, g1, b1);
          av0 = p0;
          av1 = p1;
          connu = true;
        }
        *d++ = avant;
      }
    } else {
      for (int i = 0; i < w; i += 2) {
        const unsigned p0 = F::en565(*--s), p1 = F::en565(*--s);
        *d++ = p0 | p1 << 16;
      }
    }
  }
}

void depuis_rgb888(const uint32_t *src, int pas, int x, int y, int w, int h, uint8_t *dst, int rang0, bool yuv) {
  tourne<Rgb888>(src, pas, x, y, w, h, dst, rang0, yuv);
}
void depuis_rgb565(const uint16_t *src, int pas, int x, int y, int w, int h, uint8_t *dst, int rang0, bool yuv) {
  tourne<Rgb565>(src, pas, x, y, w, h, dst, rang0, yuv);
}

}  // namespace image
