// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// From the launcher's own 0xRRGGBB pictures, or an app's RGB565, to the panel's two-byte pixels, turned by half a
// turn on the way. Plain C++: outils/essais.cpp checks them on a PC.
#pragma once
#include <stdint.h>

namespace image {

static constexpr int LARGEUR_PANNEAU = 1024, HAUTEUR_PANNEAU = 600;

// The panel in U Y V Y (yuv) or RGB565. `dst` holds rows of LARGEUR_PANNEAU pixels, the first being row `rang0`
// of the panel. Draws the zone (x, y, w, h), as the picture is seen; x and w even.
// `src`: the pixel seen at (0, 0), rows of `pas` pixels.
void depuis_rgb888(const uint32_t *src, int pas, int x, int y, int w, int h, uint8_t *dst, int rang0, bool yuv);
void depuis_rgb565(const uint16_t *src, int pas, int x, int y, int w, int h, uint8_t *dst, int rang0, bool yuv);

}  // namespace image
