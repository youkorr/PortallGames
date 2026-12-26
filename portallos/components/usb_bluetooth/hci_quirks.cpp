// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
//
// What hci_quirks.h describes. Opcodes and return parameters: Bluetooth Core Specification 5.4, Vol 4 Part E, 7.3-7.8.
#include "hci_quirks.h"

#include <cstring>

#include "hci_ledger.h"

namespace esphome {
namespace usb_bluetooth {
namespace {

constexpr uint8_t EV_COMMAND_COMPLETE = 0x0E;
constexpr uint8_t EV_COMMAND_STATUS = 0x0F;
constexpr uint8_t UNKNOWN_COMMAND = 0x01;

constexpr uint16_t OP_WRITE_LE_HOST = 0x0C6D;
constexpr uint16_t OP_READ_COMMANDS = 0x1002;
constexpr uint16_t OP_READ_FEATURES_PAGE = 0x1004;
constexpr uint16_t OP_READ_BUFFER_SIZE = 0x1005;
constexpr uint16_t OP_LE_READ_BUFFER_SIZE = 0x2002;
constexpr uint16_t OP_LE_ENCRYPT = 0x2017;
constexpr uint16_t OP_LE_RAND = 0x2018;

constexpr uint8_t FEATURE_LE = 0x40;           // page 0, byte 4
constexpr uint8_t FEATURE_LE_AND_CLASSIC = 0x02;  // page 0, byte 6
constexpr uint8_t FEATURE_SSP = 0x08;          // page 0, byte 6
constexpr uint8_t HOST_SSP = 0x01;             // page 1, byte 0: what the host has switched on
constexpr uint8_t HOST_LE = 0x02;
constexpr uint8_t HOST_LE_AND_CLASSIC = 0x04;

// What Bluedroid's start waits for, and how many bytes its parser wants after the status.
struct Awaited {
  uint16_t opcode;
  uint8_t after;
};
constexpr Awaited AWAITED[] = {
    {0x0C03, 0},   // Reset
    {0x1005, 7},   // Read Buffer Size
    {0x0C33, 0},   // Host Buffer Size
    {0x1001, 8},   // Read Local Version
    {0x1009, 6},   // Read BD_ADDR
    {0x1002, 64},  // Read Local Supported Commands (since 1.2)
    {0x1004, 10},  // Read Local Extended Features (since 1.2)
    {0x0C56, 0},   // Write Simple Pairing Mode
    {0x0C6D, 0},   // Write LE Host Support
    {0x0C7A, 0},   // Write Secure Connections Host Support
    {0x0C01, 0},   // Set Event Mask
    {0x200F, 1},   // LE Read Filter Accept List Size
    {0x2002, 3},   // LE Read Buffer Size
    {0x201C, 8},   // LE Read Supported States
    {0x2003, 8},   // LE Read Local Supported Features
    {0x202A, 1},   // LE Read Resolving List Size
    {0x2024, 0},   // LE Write Suggested Default Data Length
    {0x2023, 4},   // LE Read Suggested Default Data Length
    {0x2001, 0},   // LE Set Event Mask
};

const Awaited *awaited(uint16_t opcode) {
  for (const Awaited &a : AWAITED)
    if (a.opcode == opcode)
      return &a;
  return nullptr;
}

// code, length, credits, opcode, status; the rest is the caller's.
void complete(uint8_t *ev, uint16_t opcode, uint8_t status, uint8_t after, uint8_t credits = 1) {
  ev[0] = EV_COMMAND_COMPLETE;
  ev[1] = (uint8_t) (4 + after);
  ev[2] = credits;
  ev[3] = (uint8_t) (opcode & 0xFF);
  ev[4] = (uint8_t) (opcode >> 8);
  ev[5] = status;
}

}  // namespace

void HciQuirks::learn(const uint8_t *features) {
  memcpy(this->features_, features, sizeof(this->features_));
  this->pages_known_ = false;
  this->last_page_ = 0;
  this->shared_ = false;
}

// What Bluedroid has switched on in its controller, which is the whole of page 1.
uint8_t HciQuirks::host_page_() const {
  uint8_t v = HOST_LE;
  if ((this->features_[6] & FEATURE_SSP) != 0)
    v |= HOST_SSP;
  if (this->has_le() && (this->features_[6] & FEATURE_LE_AND_CLASSIC) != 0)
    v |= HOST_LE_AND_CLASSIC;
  return v;
}

bool HciQuirks::takes(const uint8_t *cmd, uint16_t len, Emit emit, void *arg) {
  if (cmd == nullptr || len < 3)
    return false;
  const uint16_t opcode = (uint16_t) (cmd[0] | (cmd[1] << 8));

  if (opcode == OP_READ_FEATURES_PAGE) {
    const uint8_t page = len > 3 ? cmd[3] : 0;
    this->asked_page_ = page;
    if (page == 0 || !this->pages_known_ || page <= this->last_page_)
      return false;
    uint8_t ev[6 + 10] = {};
    complete(ev, opcode, 0, 10);
    ev[6] = page;
    ev[7] = page;
    if (page == 1)
      ev[8] = this->host_page_();
    emit(ev, sizeof(ev), arg);
    return true;
  }

  if (this->has_le() || ((opcode >> 10) != 0x08 && opcode != OP_WRITE_LE_HOST))
    return false;

  if (HciLedger::answered_by_status(opcode)) {
    const uint8_t ev[6] = {EV_COMMAND_STATUS, 4, UNKNOWN_COMMAND, 1, (uint8_t) (opcode & 0xFF), (uint8_t) (opcode >> 8)};
    emit(ev, sizeof(ev), arg);
    return true;
  }
  // Done, and zeros behind it: no accept list, no feature, no state. Longer than any of these answers is, which
  // Bluedroid's parsers do not mind.
  uint8_t ev[6 + 32] = {};
  complete(ev, opcode, 0, 32);
  if (opcode == OP_LE_READ_BUFFER_SIZE) {
    ev[6] = 251;  // of a length, and a count, of its own: none of the Classic buffers is set aside for LE
    ev[8] = 2;
  } else if ((opcode == OP_LE_RAND || opcode == OP_LE_ENCRYPT) && this->random_ != nullptr) {
    for (uint8_t i = 0; i < 16; i += 4) {
      const uint32_t r = this->random_();
      memcpy(&ev[6 + i], &r, 4);
    }
  }
  emit(ev, sizeof(ev), arg);
  return true;
}

uint16_t HciQuirks::event(uint8_t *ev, uint16_t len, uint16_t room) {
  if (ev == nullptr || len < 6 || ev[1] < 4 || 2u + ev[1] > len)
    return len;
  uint16_t opcode;
  uint8_t status, credits;
  if (ev[0] == EV_COMMAND_COMPLETE) {
    credits = ev[2];
    opcode = (uint16_t) (ev[3] | (ev[4] << 8));
    status = ev[5];
  } else if (ev[0] == EV_COMMAND_STATUS && ev[2] != 0) {
    status = ev[2];
    credits = ev[3];
    opcode = (uint16_t) (ev[4] | (ev[5] << 8));
  } else {
    return len;
  }
  const Awaited *want = awaited(opcode);
  if (want == nullptr || room < 6u + want->after)
    return len;

  // Too short for the parser, or in the wrong shape: the same answer, in full.
  if (ev[0] == EV_COMMAND_STATUS || ev[1] < 4 + want->after) {
    const uint8_t had = ev[0] == EV_COMMAND_STATUS ? 0 : (uint8_t) (ev[1] - 4);
    complete(ev, opcode, status, want->after, credits);
    memset(&ev[6 + had], 0, (size_t) (want->after - had));
    len = (uint16_t) (6 + want->after);
  }

  switch (opcode) {
    case OP_READ_COMMANDS:
      // A 1.1 dongle does not know the question. None of the optional commands, then.
      ev[5] = 0;
      break;
    case OP_READ_FEATURES_PAGE:
      if (status != 0) {
        // Nor this one: its features are the ones the probe read, and it has no other page.
        ev[5] = 0;
        ev[6] = this->asked_page_;
        ev[7] = 0;
        memset(&ev[8], 0, 8);
        if (this->asked_page_ == 0)
          memcpy(&ev[8], this->features_, 8);
      }
      if (ev[6] == 0) {
        memcpy(this->features_, &ev[8], 8);
        this->last_page_ = ev[7];
        this->pages_known_ = true;
        ev[8 + 4] |= FEATURE_LE;
      } else if (ev[6] == 1) {
        ev[8] |= HOST_LE;
      }
      if (ev[7] < 1)
        ev[7] = 1;
      break;
    case OP_READ_BUFFER_SIZE:
      if (this->shared_) {
        const uint16_t count = (uint16_t) (ev[9] | (ev[10] << 8));
        if (count > LE_SHARE + 2) {
          ev[9] = (uint8_t) (count - LE_SHARE);
          ev[10] = (uint8_t) ((count - LE_SHARE) >> 8);
        } else {
          this->shared_ = false;
        }
      }
      break;
    case OP_LE_READ_BUFFER_SIZE:
      if (this->shared_ && ev[5] == 0 && ev[8] == 0)
        ev[8] = LE_SHARE;
      break;
    default:
      break;
  }
  return len;
}

}  // namespace usb_bluetooth
}  // namespace esphome
