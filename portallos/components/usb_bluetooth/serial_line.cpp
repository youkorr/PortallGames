// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "serial_line.h"

#include <cstring>

namespace esphome {
namespace usb_bluetooth {

static constexpr uint8_t DATA = 0xC5;
static constexpr uint8_t BEAT = 0xC6;
static constexpr uint8_t BOOT = 0xC7;

// CCITT, four bits at a time.
uint16_t SerialLine::crc16(uint16_t crc, const uint8_t *bytes, size_t n) {
  static const uint16_t T[16] = {0x0000, 0x1021, 0x2042, 0x3063, 0x4084, 0x50A5, 0x60C6, 0x70E7,
                                 0x8108, 0x9129, 0xA14A, 0xB16B, 0xC18C, 0xD1AD, 0xE1CE, 0xF1EF};
  for (; n != 0; n--, bytes++) {
    crc = (uint16_t) ((crc << 4) ^ T[(crc >> 12) ^ (*bytes >> 4)]);
    crc = (uint16_t) ((crc << 4) ^ T[(crc >> 12) ^ (*bytes & 0x0F)]);
  }
  return crc;
}

void SerialLine::mute() {
  this->numbered_ = false;
  this->next_mode_ = FRESH | MUTE;
}

void SerialLine::listen() {
  this->numbered_ = false;
  this->known_ = false;
  this->next_mode_ = FRESH | BARE;
}

void SerialLine::number(uint8_t epoch, uint32_t now_ms) {
  this->good_ms_ = now_ms;
  this->next_mode_ = FRESH | NUMBERED | epoch;
  this->numbered_ = true;
}

void SerialLine::take_mode_() {
  const uint32_t next = this->next_mode_.exchange(0);
  if ((next & FRESH) == 0)
    return;
  this->mode_ = next & MODE;
  this->epoch_ = (uint8_t) next;
  this->count_ = 0;
  this->want_ = 0;
  this->asked_ever_ = false;
  this->gap_ = false;
  this->too_much_ = false;
  this->restarted_ = false;
}

void SerialLine::feed(const uint8_t *bytes, size_t n, uint32_t at_ms) {
  this->take_mode_();
  if (this->mode_ == MUTE)
    return;
  // The bytes of a frame follow each other. More of them after a pause: what the frame still wanted is lost.
  if (this->count_ != 0 && at_ms - this->last_byte_ms_ > PAUSE_MS) {
    this->cut_(1);
    this->parse_(at_ms);
  }
  this->last_byte_ms_ = at_ms;
  while (n != 0 && !this->too_much_) {
    size_t k = sizeof(this->held_) - this->count_;
    if (k > n)
      k = n;
    memcpy(&this->held_[this->count_], bytes, k);
    this->count_ += k;
    bytes += k;
    n -= k;
    this->parse_(at_ms);
  }
}

void SerialLine::parse_(uint32_t at_ms) {
  if (this->mode_ == BARE)
    this->parse_bare_();
  else
    this->parse_numbered_(at_ms);
}

// Among whatever else is on the line, one event: 04 0E len credits 7E FC status "LXBT" protocol, firmware (3), baud (4),
// flags and more.
void SerialLine::parse_bare_() {
  while (true) {
    size_t i = 0;
    while (i < this->count_ && this->held_[i] != 0x04)
      i++;
    this->cut_(i);
    if (this->count_ < 6)
      return;
    if (this->held_[1] != 0x0E || this->held_[2] < 17 || this->held_[4] != 0x7E || this->held_[5] != 0xFC) {
      this->cut_(1);
      continue;
    }
    const size_t whole = 3u + this->held_[2];
    if (this->count_ < whole)
      return;
    const uint8_t *p = this->held_;
    if (p[6] == 0 && memcmp(&p[7], "LXBT", 4) == 0 && !this->known_) {
      this->identity_.protocol = p[11];
      memcpy(this->identity_.version, &p[12], 3);
      this->identity_.baud =
          (uint32_t) p[15] | (uint32_t) p[16] << 8 | (uint32_t) p[17] << 16 | (uint32_t) p[18] << 24;
      this->identity_.flags = p[19];
      this->known_ = true;
    }
    this->cut_(whole);
  }
}

void SerialLine::parse_numbered_(uint32_t at_ms) {
  while (!this->too_much_) {
    size_t i = 0;
    while (i < this->count_ && this->held_[i] != DATA && this->held_[i] != BEAT && this->held_[i] != BOOT)
      i++;
    this->cut_(i);
    if (this->count_ < 5)
      return;
    const uint8_t *p = this->held_;

    if (p[0] == DATA) {
      const size_t len = (size_t) (p[2] | p[3] << 8);
      if (len < 3 || len > LONGEST || p[4] != (uint8_t) (p[1] ^ p[2] ^ p[3] ^ this->epoch_ ^ 0x5A)) {
        this->cut_(1);
        continue;
      }
      if (this->count_ < 5 + len + 2)
        return;
      if (!this->checks_(this->epoch_, 5 + len)) {
        this->damaged_++;
        this->cut_(1);
        continue;
      }
      this->good_ms_ = at_ms;
      const int8_t ahead = (int8_t) (p[1] - (uint8_t) this->want_);
      if (ahead == 0) {
        this->want_++;
        this->gap_ = false;
        this->hooks_.packet(&this->held_[5], (uint16_t) len);
      } else if (ahead > 0) {
        this->missing_((uint32_t) ahead, at_ms);
      }  // below: it came before
      this->cut_(5 + len + 2);
      continue;
    }

    const bool boot = p[0] == BOOT;
    if (!this->checks_(boot ? 0 : this->epoch_, 3)) {
      this->cut_(1);
      continue;
    }
    const uint16_t value = (uint16_t) (p[1] | p[2] << 8);
    this->cut_(5);
    if (boot) {
      this->restarted_ = true;
      continue;
    }
    this->good_ms_ = at_ms;
    const uint16_t ahead = (uint16_t) (value - this->want_);
    if (ahead != 0)
      this->missing_(ahead, at_ms);
  }
}

// `n` packets are missing, from want_ on.
void SerialLine::missing_(uint32_t n, uint32_t at_ms) {
  if (!this->gap_) {
    this->gap_ms_ = at_ms;
    this->gap_ = true;
    this->asked_ever_ = false;
    this->gaps_++;
  }
  if (n > KEPT) {
    this->too_much_ = true;
    return;
  }
  const bool due =
      !this->asked_ever_ || this->asked_ != this->want_ || at_ms - this->asked_ms_ > ASK_AGAIN_MS;
  if (due && this->hooks_.resend((uint8_t) this->want_)) {
    this->asked_ = this->want_;
    this->asked_ms_ = at_ms;
    this->asked_ever_ = true;
  }
}

void SerialLine::cut_(size_t n) {
  this->count_ -= n;
  if (n != 0 && this->count_ != 0)
    memmove(this->held_, &this->held_[n], this->count_);
}

bool SerialLine::checks_(uint8_t epoch, size_t n) const {
  return crc16(crc_start(epoch), this->held_, n) == (uint16_t) (this->held_[n] | this->held_[n + 1] << 8);
}

bool SerialLine::identity(Identity *out) const {
  if (!this->known_)
    return false;
  *out = this->identity_;
  return true;
}

const char *SerialLine::trouble(uint32_t now_ms) const {
  if (!this->numbered_)
    return nullptr;
  // Also when not a byte has come since number(): then nothing else here says anything about this epoch yet.
  if ((int32_t) (now_ms - this->good_ms_) > (int32_t) GIVE_UP_MS)
    return "nothing came from it for 3 s";
  if (this->next_mode_ != 0)
    return nullptr;
  if (this->restarted_)
    return "it has restarted by itself";
  if (this->too_much_)
    return "too much was lost at once";
  if (this->gap_ && (int32_t) (now_ms - this->gap_ms_) > (int32_t) GIVE_UP_MS)
    return "what was lost could not be fetched again";
  return nullptr;
}

}  // namespace usb_bluetooth
}  // namespace esphome
