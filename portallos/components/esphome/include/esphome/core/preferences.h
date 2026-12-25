// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// Small records kept over a restart, in this firmware's own part of NVS.
#pragma once
#include <cstddef>
#include <cstdint>

namespace esphome {
class ESPPreferenceObject {
 public:
  ESPPreferenceObject() = default;
  ESPPreferenceObject(uint32_t cle, size_t taille) : cle_(cle), taille_(taille) {}
  template<typename T> bool load(T *v) { return sizeof(T) == this->taille_ && lit(this->cle_, v, sizeof(T)); }
  template<typename T> bool save(const T *v) { return sizeof(T) == this->taille_ && ecrit(this->cle_, v, sizeof(T)); }

 protected:
  static bool lit(uint32_t cle, void *v, size_t n);
  static bool ecrit(uint32_t cle, const void *v, size_t n);
  uint32_t cle_{0};
  size_t taille_{0};
};
class ESPPreferences {
 public:
  template<typename T> ESPPreferenceObject make_preference(uint32_t cle) { return {cle, sizeof(T)}; }
};
extern ESPPreferences *global_preferences;
}  // namespace esphome
