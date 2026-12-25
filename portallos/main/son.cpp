// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "son.h"

#include <atomic>
#include "bluetooth.h"
#include "rythme.h"

namespace son {
static std::atomic<float> gain{1.0f};
static std::atomic<bool> coupe_{false};
// The engine plays from a buffer it keeps under 100 ms (17 640 bytes): aim well inside, so neither a late packet
// nor a clock that runs fast is heard.
static constexpr uint32_t BUT = 12000;
static constexpr size_t BLOC = 240;

void volume(int pct) {
  const float v = (pct < 0 ? 0 : pct > 100 ? 100 : pct) / 100.0f;
  gain = v * v;                                  // an ear hears by ratios
}
void coupe(bool oui) { coupe_ = oui; }

void ecrit(const int16_t *t, size_t n, unsigned rate) {
  static Rythme rythme;
  static int16_t sortie[2 * (BLOC * 2 + 2)];     // down to 22 kHz sources
  if (coupe_ || rate < 22050 || rate > 48000 || !bluetooth::enceinte_la()) return;
  const float g = gain;
  while (n) {
    const size_t k = n < BLOC ? n : BLOC;
    const size_t o = rythme.passe(t, k, sortie, Rythme::pas(rate, bluetooth::attente(), BUT), g);
    if (o) bluetooth::joue(sortie, o);
    t += 2 * k;
    n -= k;
  }
}
}  // namespace son
