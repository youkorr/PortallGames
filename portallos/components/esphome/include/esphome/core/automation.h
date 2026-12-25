// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#pragma once
#include <functional>
#include <utility>

namespace esphome {
// What happened, handed to whoever asked.
template<typename... Ts> class Trigger {
 public:
  explicit Trigger(std::function<void(Ts...)> fn = {}) : fn_(std::move(fn)) {}
  void trigger(Ts... x) {
    if (this->fn_)
      this->fn_(x...);
  }

 protected:
  std::function<void(Ts...)> fn_;
};
template<typename... Ts> class Action {
 public:
  virtual ~Action() = default;
  virtual void play(const Ts &...x) = 0;
};
template<typename T> class Parented {
 protected:
  T *parent_{nullptr};
};
}  // namespace esphome
