// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The chip's JPEG engine: Tower's pictures and the launcher's own.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace jpeg {
// A whole picture into `out` (rows of `pas` pixels, `place` bytes), RGB565 or, in the panel's own buffers when it
// reads YUV, U Y V Y. False when it is not one, or too big.
bool decode(const void *jpg, size_t n, uint16_t *out, int pas, size_t place, int *w, int *h);
// A picture of the whole panel that was not turned for it, into the panel's own buffer `out`, turned on the way.
// False when it is a 4:2:2 one, which Tower sends turned: nothing was done.
bool decode_tourne(const void *jpg, size_t n, uint16_t *out, int *w, int *h);
// One of the launcher's own, as 0xRRGGBB.
bool decode_rgb(const void *jpg, size_t n, uint32_t *out, int w, int h);
}  // namespace jpeg
