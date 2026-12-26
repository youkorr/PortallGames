// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// What this engine asks a dongle for itself, without Bluedroid hearing of it, and which packets carry the sound.
// Plain bytes, no RTOS: outils/essais.cpp checks them.
#pragma once

#include <cstdint>

namespace esphome {
namespace usb_bluetooth {

static constexpr uint16_t MAKER_CSR = 10;        // of Read Local Version
static constexpr uint16_t HCI_CSR = 0xFC00;      // that maker's own command: answered by an event of its own

static inline uint16_t le16(const uint8_t *p) { return (uint16_t) (p[0] | (p[1] << 8)); }

/* An event (code, length, parameters) that answers `opcode`: what follows the opcode, from its status on, and how long
 * that is; -1 for an event that answers something else. A Command Status is its status alone. */
static inline int aside_answer(uint16_t opcode, const uint8_t *ev, uint16_t len, const uint8_t **what) {
  if (len < 6 || 2u + ev[1] > len)
    return -1;
  if (ev[0] == 0x0E && ev[1] >= 4 && le16(ev + 3) == opcode) {
    *what = ev + 5;
    return ev[1] - 3;
  }
  if (ev[0] == 0x0F && ev[1] >= 4 && le16(ev + 4) == opcode) {
    *what = ev + 2;
    return 1;
  }
  if (ev[0] == 0xFF && opcode == HCI_CSR && ev[2] == 0xC2) {
    *what = ev + 2;
    return ev[1];
  }
  return -1;
}

/* A CSR's own variables: a type (0 read, 2 write; 1 comes back), a length in words, a sequence, the variable, a status,
 * four words of value. Two of them are how strong it sends, in dBm: where a link starts, and what it goes up to. They
 * live in the dongle's memory: unplugged, it has its own again. */
static constexpr uint16_t CSR_POWER_MOST = 0x6827, CSR_POWER_FIRST = 0x682B;
static constexpr uint8_t CSR_LENGTH = 19;
static inline void csr_question(bool write, uint16_t sequence, uint16_t variable, int8_t value, uint8_t *to) {
  const uint16_t words[9] = {(uint16_t) (write ? 2 : 0), 9, sequence, variable, 0, (uint16_t) (int16_t) (write ? value : 0),
                             0, 0, 0};
  *to++ = 0xC2;
  for (uint16_t w : words) {
    *to++ = (uint8_t) w;
    *to++ = (uint8_t) (w >> 8);
  }
}
static inline bool csr_value(const uint8_t *from, int n, uint16_t variable, int8_t *value) {
  if (n < 12 || from[0] != 0xC2 || le16(from + 1) != 1 || le16(from + 7) != variable || le16(from + 9) != 0)
    return false;
  *value = (int8_t) from[11];
  return true;
}

// The links that are up: whose handle is whose. Addresses as Bluedroid writes them, the other way round from HCI's.
class Links {
 public:
  void note(const uint8_t *ev, uint16_t len) {
    if (len >= 13 && ev[0] == 0x03 && ev[2] == 0 && ev[11] == 1) {
      const uint16_t handle = le16(ev + 3) & 0x0FFF;
      this->drop_(handle);
      for (Link &l : this->links_)
        if (!l.up) {
          l.up = true;
          l.handle = handle;
          for (int i = 0; i < 6; i++)
            l.addr[i] = ev[10 - i];
          break;
        }
    }
    if (len >= 6 && ev[0] == 0x05 && ev[2] == 0)
      this->drop_(le16(ev + 3) & 0x0FFF);
  }
  void clear() {
    for (Link &l : this->links_)
      l.up = false;
  }
  int handle(const uint8_t *addr) const {
    for (const Link &l : this->links_) {
      int same = 0;
      while (same < 6 && l.addr[same] == addr[same])
        same++;
      if (l.up && same == 6)
        return l.handle;
    }
    return -1;
  }

 private:
  struct Link {
    bool up;
    uint16_t handle;
    uint8_t addr[6];
  };
  void drop_(uint16_t handle) {
    for (Link &l : this->links_)
      if (l.handle == handle)
        l.up = false;
  }
  Link links_[8]{};
};

/* The sound's ACL packets, kept from the radio while somebody measures what the rest of its work costs. The sound is the
 * only thing here that sends long L2CAP packets while it plays; one that does not fit in the dongle's buffers comes in
 * pieces, and what was decided at its beginning holds for them. */
class SoundSieve {
 public:
  static constexpr uint16_t LONG = 128;
  bool keeps(const uint8_t *acl, uint16_t len, bool wanted) {
    if (len < 4)
      return false;
    const uint16_t handle = le16(acl) & 0x0FFF;
    if (((acl[1] >> 4) & 3) != 1) {              // a beginning
      this->keeping_ = wanted && len >= 8 && le16(acl + 4) >= LONG;
      this->handle_ = handle;
    }
    return this->keeping_ && handle == this->handle_;
  }

 private:
  bool keeping_{false};
  uint16_t handle_{0};
};

}  // namespace usb_bluetooth
}  // namespace esphome
