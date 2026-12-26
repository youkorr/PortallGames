// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#pragma once

#include <cstddef>
#include <cstdint>

#include "serial_line.h"

struct usbh_hubport;

namespace esphome {
namespace usb_bluetooth {

/* An ESP32 that serves as a Bluetooth dongle, plugged in through the USB-serial chip of its board: an M5Stack Atom Lite
 * and its like. serial_line.h has what is said over it; this is the USB under it, with CherryUSB. One at a time.
 *
 * The chip empties itself of ~75 bytes a millisecond into some hundred bytes of room, so a read is always waiting:
 * the interrupt that ends one starts the next into another buffer, and a task of our own takes the bytes from there. */

// A USB-serial chip these boards carry: FTDI's, or one that says it is.
bool serial_chip(uint16_t vendor, uint16_t product);

// Sets the line up, restarts the ESP32 behind it -- one that kept its power through the panel's own restart still holds
// its old links --, asks it who it is and has it number its packets. About two seconds, on the caller's task.
// nullptr when the line is open, or why it is not.
const char *serial_open(struct usbh_hubport *hport, uint8_t intf_index, SerialLine::Identity *who);
// Nothing more is taken from it. The chip itself is still read, for the next serial_open().
void serial_close();
// This device is the one the open line belongs to.
bool serial_is_open(const struct usbh_hubport *hport);

// One H4 packet, type byte first. Waits until the chip has taken it. 0, or CherryUSB's error.
int serial_send(const uint8_t *packet, uint16_t len);
// The next event -- code, length, parameters -- for as long as nobody has taken the packets. Its length, or -1.
int serial_next_event(uint8_t *event, size_t room, uint32_t patience_ms);
// Every packet from now on, on the reader's task.
void serial_give(void (*sink)(uint8_t *packet, uint16_t len));

// Why the open line is to be given up, or nullptr.
const char *serial_trouble();
// From CherryUSB's own task, when a device has left.
void serial_unplugged();

struct SerialCounts {
  uint32_t gaps;      // losses made good
  uint32_t damaged;   // frames that failed their check
  uint32_t overruns;  // times the chip said it had no room left, or this side had none
};
SerialCounts serial_counts();

}  // namespace usb_bluetooth
}  // namespace esphome
