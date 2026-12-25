// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The game's 48 kHz sound at the 44.1 kHz of Bluetooth speakers. Plain C++.
#pragma once
#include <stddef.h>
#include <stdint.h>

class Rythme {
 public:
  // `n` stereo frames in, at `pas` input frames an output one, times `gain`. Returns the frames written,
  // at most n / pas + 2.
  size_t passe(const int16_t *in, size_t n, int16_t *out, float pas, float gain) {
    size_t o = 0;
    for (size_t i = 0; i < n; i++) {
      for (int c = 0; c < 2; c++) {
        h_[c][0] = h_[c][1];
        h_[c][1] = h_[c][2];
        h_[c][2] = h_[c][3];
        h_[c][3] = in[2 * i + c];
      }
      while (phase_ < 1.0f) {
        for (int c = 0; c < 2; c++) {            // a cubic through four samples, between the middle two
          const float a = h_[c][0], b = h_[c][1], d = h_[c][2], e = h_[c][3], t = phase_;
          const float v = b + 0.5f * t * (d - a + t * (2 * a - 5 * b + 4 * d - e + t * (3 * (b - d) + e - a)));
          const float s = v * gain;
          out[2 * o + c] = s >= 32767.0f ? 32767 : s <= -32768.0f ? -32768 : (int16_t)(s < 0 ? s - 0.5f : s + 0.5f);
        }
        o++;
        phase_ += pas;
      }
      phase_ -= 1.0f;
    }
    return o;
  }

  // The step that keeps `attente` bytes near `but`: the speaker's clock and Tower's never quite agree.
  static float pas(unsigned rate, uint32_t attente, uint32_t but) {
    float ecart = ((float)attente - (float)but) / (float)but * 0.01f;
    if (ecart > 0.005f) ecart = 0.005f;
    if (ecart < -0.005f) ecart = -0.005f;
    return (float)rate / 44100.0f * (1.0f + ecart);
  }

 private:
  float h_[2][4] = {};
  float phase_ = 0;
};
