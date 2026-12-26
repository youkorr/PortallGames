# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
# Portall's Bluetooth engine, from https://github.com/youkorr/esphome_esp-video at e2d4c63 (usb_bluetooth), with the
# few lines marked "PortallOS" in it. firmware/ is Realtek's patch for the TP-Link UB500: see its own licence.
# hci_quirks (dongles older than Bluedroid), serial_line and serial_dongle (an ESP32 as a dongle) are PortallOS' own.
idf_component_register(
  SRCS a2dp.cpp hci_ledger.cpp hci_quirks.cpp hid.cpp hid_descriptor.cpp keys.cpp serial_dongle.cpp serial_line.cpp
       usb_bluetooth.cpp
  INCLUDE_DIRS .
  REQUIRES esphome
  PRIV_REQUIRES bt esp_timer cherryusb_patch)
