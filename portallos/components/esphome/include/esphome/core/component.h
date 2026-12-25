// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
//
// The few names of ESPHome that usb_bluetooth is written with, so the Bluetooth engine of Portall runs here as it
// is there. Ours: not a line comes from ESPHome.
#pragma once
#include "esphome/core/defines.h"

namespace esphome {
namespace setup_priority {
static constexpr float LATE = -100.0f;
}
class Component {
 public:
  virtual ~Component() = default;
  virtual void setup() {}
  virtual void loop() {}
  virtual void dump_config() {}
  virtual float get_setup_priority() const { return 0.0f; }
};
}  // namespace esphome
