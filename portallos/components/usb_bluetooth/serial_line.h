// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>

namespace esphome {
namespace usb_bluetooth {

/* What comes from an ESP32 that serves as a dongle behind a USB-serial chip (an M5Stack Atom Lite, firmware 2.0).
 *
 * HCI runs over it as over any serial line: H4, a type byte in front of every packet. Such a chip has some hundred
 * bytes of room and no way to stop the ESP32, so now and then a byte is lost on the way here, and bare H4 never finds
 * its feet again. The dongle therefore numbers its packets once it is asked to (vendor command FC7A, with a number
 * that is new each time, the epoch, which goes into every checksum):
 *
 *   data  C5 seq len_lo len_hi check <H4 packet> crc_lo crc_hi
 *   beat  C6 next_lo next_hi crc_lo crc_hi    five times a second and more: the number the next packet will get
 *   boot  C7 reason 0 crc_lo crc_hi           it has just started again: nothing it was told still holds
 *
 * What does not check out is skipped, and from a gap on the packets are asked for again (FC79), the dongle having
 * kept the last 127. The way there needs none of this: the chip makes the panel wait when it is full.
 *
 * Bytes in, packets out, no RTOS: feed() is called by one task, the rest from any other. Times are the bytes' own, when
 * they arrived, so a task that comes late does not take a full queue for a pause. */
class SerialLine {
 public:
  // The longest packet the dongle sends: the type byte, an ACL header and 1021 bytes, and some.
  static constexpr uint16_t LONGEST = 1100;
  static constexpr uint8_t NUMBERS = 0x08;  // Identity::flags: it can number its packets

  struct Identity {
    uint8_t protocol;
    uint8_t version[3];
    uint32_t baud;
    uint8_t flags;
  };
  struct Hooks {
    // A whole packet, type byte first, each one once and in order. More bytes of the line may stand right behind it.
    void (*packet)(uint8_t *packet, uint16_t len);
    // Asks for the packets from `from` on again. False: not now, it will be asked for at the next occasion.
    bool (*resend)(uint8_t from);
  };

  void set_hooks(const Hooks &hooks) { this->hooks_ = hooks; }

  // From the next byte on: nothing is listened to,
  void mute();
  // or a dongle's word about itself is waited for,
  void listen();
  // or numbered packets of this epoch (1 .. 255) are taken. Before the dongle is told that epoch.
  void number(uint8_t epoch, uint32_t now_ms);

  void feed(const uint8_t *bytes, size_t n, uint32_t at_ms);

  // Who answered since listen().
  bool identity(Identity *out) const;
  // Why this line is to be given up, or nullptr.
  const char *trouble(uint32_t now_ms) const;
  // Losses made good, and frames that failed their check.
  uint32_t gaps() const { return this->gaps_; }
  uint32_t damaged() const { return this->damaged_; }

  static uint16_t crc16(uint16_t crc, const uint8_t *bytes, size_t n);
  static uint16_t crc_start(uint8_t epoch) { return (uint16_t) (0xFFFF ^ (epoch << 8 | epoch)); }

  static constexpr uint32_t KEPT = 127;         // packets the dongle can send again
  static constexpr uint32_t PAUSE_MS = 20;      // inside a frame: the rest of it is lost
  static constexpr uint32_t ASK_AGAIN_MS = 60;  // an answer waits behind the sound that goes out
  static constexpr uint32_t GIVE_UP_MS = 3000;

 private:
  // The low byte is the epoch.
  enum : uint32_t { MUTE = 0x100, BARE = 0x200, NUMBERED = 0x300, MODE = 0x300, FRESH = 0x400 };

  void take_mode_();
  void parse_(uint32_t at_ms);
  void parse_bare_();
  void parse_numbered_(uint32_t at_ms);
  void missing_(uint32_t n, uint32_t at_ms);
  void cut_(size_t n);
  bool checks_(uint8_t epoch, size_t n) const;

  Hooks hooks_{};
  std::atomic<uint32_t> next_mode_{0};
  uint32_t mode_{MUTE};
  uint8_t epoch_{0};

  uint8_t held_[5 + LONGEST + 2]{};
  size_t count_{0};
  uint32_t last_byte_ms_{0};

  uint16_t want_{0};  // the next packet's number
  uint16_t asked_{0};
  uint32_t asked_ms_{0};
  bool asked_ever_{false};

  Identity identity_{};
  std::atomic<bool> known_{false};
  std::atomic<bool> numbered_{false};
  std::atomic<bool> restarted_{false};
  std::atomic<bool> too_much_{false};  // more is missing than the dongle keeps
  std::atomic<bool> gap_{false};
  std::atomic<uint32_t> gap_ms_{0};
  std::atomic<uint32_t> good_ms_{0};  // the last frame that checked out
  std::atomic<uint32_t> gaps_{0};
  std::atomic<uint32_t> damaged_{0};
};

}  // namespace usb_bluetooth
}  // namespace esphome
