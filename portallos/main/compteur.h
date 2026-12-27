// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// How fast bytes go by: over a whole measure, and at this moment. Plain C++: outils/essais.cpp tries it.
#pragma once
#include <stdint.h>

class Compteur {
 public:
  static constexpr int64_t PRISE = 1000000, PAS = 100000;      // µs
  // n bytes at t, in µs. The first second is TCP finding its pace: it does not count.
  void passe(int64_t t, uint32_t n) {
    vers(t);
    pas_[ici_ % PAS_GARDES] += n;
    if (!debut_) debut_ = t;
    if (depuis_) {
      octets_ += n;
      dernier_ = t;
    } else if (t - debut_ >= PRISE) {
      depuis_ = dernier_ = t;
    }
  }
  // Mbit/s over the last half second: the tenth of a second that is not over is left out.
  float direct(int64_t t) {
    vers(t);
    uint32_t n = 0;
    for (int i = 1; i < PAS_GARDES; i++) n += pas_[(ici_ + i) % PAS_GARDES];
    return (float)n * 8 / (float)((PAS_GARDES - 1) * PAS);
  }
  // Mbit/s from the second second to the last byte; 0: too short a measure.
  float total() const { return dernier_ > depuis_ ? (float)((double)octets_ * 8 / (double)(dernier_ - depuis_)) : 0; }

 private:
  static constexpr int PAS_GARDES = 6;
  void vers(int64_t t) {
    const int64_t k = t / PAS;
    if (k - ici_ >= PAS_GARDES) ici_ = k - PAS_GARDES;
    while (ici_ < k) pas_[++ici_ % PAS_GARDES] = 0;
  }
  uint32_t pas_[PAS_GARDES] = {};
  int64_t ici_ = 0, debut_ = 0, depuis_ = 0, dernier_ = 0;
  uint64_t octets_ = 0;
};
