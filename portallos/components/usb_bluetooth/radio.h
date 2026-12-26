// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// PortallOS: what can be tried between the dongle and the speaker, to measure what the sound costs the Wi-Fi beside
// it (main/banc.cpp). Until somebody asks, nothing of it is set and Bluedroid does as it always does.
#pragma once

#include <cstdint>
#include <cstring>

namespace esphome {
namespace usb_bluetooth {

// The sound's bitpool at most, from now on: a lower one is less to send. 0: Bluedroid's own aim, 328 kbit/s. `playing`:
// a stream runs, and is to follow.
void radio_bitpool(uint8_t most, bool playing);
// Towards this device, packets of 3 or of 2 Mbit/s only. 0: whichever the dongle finds best.
bool radio_packets(const uint8_t *addr, uint8_t mbit);
// The hops stay `mhz` away from the middle of this Wi-Fi channel. 0: they go everywhere.
bool radio_avoid(uint8_t wifi_channel, uint8_t mhz);

// The 79 channels as the dongle is told them, one bit each: k is 2402 + k MHz. Wi-Fi's 1 to 13 are 5 MHz apart from
// 2412 on.
static inline void radio_map(uint8_t wifi_channel, uint8_t mhz, uint8_t map[10]) {
  std::memset(map, 0, 10);
  const int middle = 2407 + 5 * wifi_channel;
  for (int k = 0; k < 79; k++) {
    const int away = 2402 + k < middle ? middle - 2402 - k : 2402 + k - middle;
    if (mhz == 0 || wifi_channel < 1 || wifi_channel > 13 || away > mhz)
      map[k / 8] |= (uint8_t) (1u << (k % 8));
  }
}

}  // namespace usb_bluetooth
}  // namespace esphome
