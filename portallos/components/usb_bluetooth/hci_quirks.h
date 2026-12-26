// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#pragma once

#include <cstddef>
#include <cstdint>

namespace esphome {
namespace usb_bluetooth {

/* What an old dongle does not say, said for it.
 *
 * Bluedroid is built here with its LE half, though nothing in this engine uses it. Read in ESP-IDF v5.5.6, that half
 * costs two things on a dongle older than itself:
 *
 *   - its start (controller.c) waits for each answer with no way out, and its parser (hci_packet_parser.c) asserts on
 *     an answer shorter than the full one BEFORE it looks at the status. A dongle that says "unknown command" in four
 *     bytes, or with a Command Status, stops the panel or leaves Bluetooth waiting for ever;
 *   - the first link, whatever it carries, asks for LE's packet length (l2c_utils.c), which asserts on a controller
 *     without LE. A Bluetooth 2.0 dongle (a CSR 0A12:0001, features FF FF 8F FE 9B F9 00 80) starts perfectly and
 *     takes the panel down when a speaker connects. So does a copied CSR8510: it has LE and says it has no page of
 *     features that could show it.
 *
 * So such a dongle is given an LE half that exists only here: its commands never leave the panel, and they are answered
 * as a controller with nothing of LE to offer would. A dongle that has LE and says so -- Realtek, Broadcom, an ESP32 --
 * goes through untouched, byte for byte.
 *
 * Plain bytes, no RTOS and no lock, like hci_ledger.h: the transport holds the ledger's lock around every call. */
class HciQuirks {
 public:
  using Emit = void (*)(const uint8_t *event, uint16_t len, void *arg);

  // LE Rand and LE Encrypt have to return something: 32 random bits at a time.
  void set_random(uint32_t (*random)()) { this->random_ = random; }

  // The probe's own reading of the dongle that is there now: Read Local Supported Features' eight bytes.
  void learn(const uint8_t *features);
  // LE Read Buffer Size's count: 0 is a dongle whose LE links use the Classic ones' buffers.
  void learn_le_buffers(uint8_t count) { this->shared_ = this->has_le() && count == 0; }

  bool has_le() const { return (this->features_[4] & 0x40) != 0; }
  bool shares_buffers() const { return this->shared_; }

  // A command of Bluedroid's (opcode, length, parameters) before it goes anywhere. True: it is not for this dongle and
  // has been answered with `emit`.
  bool takes(const uint8_t *cmd, uint16_t len, Emit emit, void *arg);
  // An event of the dongle's (code, length, parameters) before Bluedroid sees it, changed in place. Returns its length,
  // which may be up to 70 bytes where it was shorter: `room` is what the buffer holds.
  uint16_t event(uint8_t *ev, uint16_t len, uint16_t room);

  // Kept back for LE links on a dongle that shares its buffers. Bluedroid would keep one: measured on a copied CSR8510
  // (ten buffers in all), a speaker's stream takes the others and the dongle resets itself when a second device comes.
  static constexpr uint8_t LE_SHARE = 4;

 private:
  uint8_t host_page_() const;

  uint8_t features_[8]{};
  // The highest page of features the dongle has, once it has said so.
  uint8_t last_page_{0};
  bool pages_known_{false};
  bool shared_{false};
  uint8_t asked_page_{0};
  uint32_t (*random_)(){nullptr};
};

}  // namespace usb_bluetooth
}  // namespace esphome
