// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "serial_dongle.h"

#include <atomic>
#include <cstring>

#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "usbh_core.h"

namespace esphome {
namespace usb_bluetooth {
namespace {

const char *const TAG = "usb_bluetooth";

// FTDI's vendor requests. 750000 baud is 3 MHz / 4; the rate, the format and the latency are what the dongle's own
// firmware was measured with.
constexpr uint8_t REQ_MODEM_LINES = 0x01;
constexpr uint8_t REQ_FLOW = 0x02;
constexpr uint8_t REQ_BAUD = 0x03;
constexpr uint8_t REQ_FORMAT = 0x04;
constexpr uint8_t REQ_LATENCY = 0x09;
constexpr uint16_t BAUD_750000 = 4;
constexpr uint16_t FORMAT_8N1 = 0x0008;
constexpr uint16_t LINES_RELEASED = 0x0300;  // DTR and RTS: held, either would keep the ESP32 down or in its loader
constexpr uint16_t RTS_ON = 0x0202;          // RTS is the ESP32's reset
constexpr uint16_t RTS_OFF = 0x0200;
constexpr uint16_t LATENCY_MS = 2;

constexpr uint8_t STATUS_BYTES = 2;  // in front of every packet the chip sends
constexpr uint8_t STATUS_OVERRUN = 0x02;

constexpr uint32_t BUFFERS = 16;
constexpr uint32_t BUFFER = 512;
constexpr uint32_t SEND = 1152;  // SerialLine::LONGEST and to a whole cache line
constexpr uint32_t SEND_MS = 1000;
constexpr uint32_t RESET_MS = 100;
constexpr uint32_t BOOT_MS = 1200;  // its ROM talks at another rate meanwhile
constexpr uint32_t ANSWER_MS = 600;
constexpr uint8_t TRIES = 3;
constexpr uint32_t BAD_READS = 200;  // in a row, a millisecond apart

constexpr uint16_t OP_IDENTIFY = 0xFC7E;
constexpr uint16_t OP_NUMBER = 0xFC7A;

struct Filled {
  volatile uint32_t len;
  volatile uint32_t at_ms;
};
struct Event {
  uint16_t len;
  uint8_t bytes[258];
};

struct Port {
  struct usbh_hubport *hport;
  struct usb_endpoint_descriptor *in, *out;
  uint32_t mps;
  // One URB per endpoint for as long as the device is there: CherryUSB keeps DATA0/DATA1 in it.
  struct usbh_urb in_urb, out_urb;
  uint8_t *buffers;  // BUFFERS of BUFFER bytes, then SEND bytes to send from
  Filled filled[BUFFERS];
  SemaphoreHandle_t out_lock;
  QueueHandle_t events;
  TaskHandle_t reader;
};
Port g{};
SerialLine g_line;
// Buffers head .. tail are full; the controller writes into `head`. Counted on, never wrapped.
std::atomic<uint32_t> g_head{0}, g_tail{0};
std::atomic<bool> g_reading{false};  // a read is with the controller
std::atomic<bool> g_running{false};  // the reader's task is there
std::atomic<bool> g_open{false};
std::atomic<bool> g_gone{false};   // it has left the socket
std::atomic<bool> g_stuck{false};  // it took nothing for SEND_MS
std::atomic<uint32_t> g_bad_reads{0};
std::atomic<uint32_t> g_overruns{0};
std::atomic<uint32_t> g_bytes{0};
std::atomic<void (*)(uint8_t *, uint16_t)> g_sink{nullptr};

uint32_t now_ms() { return (uint32_t) (esp_timer_get_time() / 1000); }

void read_done(void *arg, int result);

int read_next() {
  usbh_bulk_urb_fill(&g.in_urb, g.hport, g.in, g.buffers + (g_head % BUFFERS) * BUFFER, BUFFER, 0, read_done, nullptr);
  g_reading = true;
  const int err = usbh_submit_urb(&g.in_urb);
  if (err < 0)
    g_reading = false;
  return err;
}

// In the USB interrupt -- or, with -USB_ERR_SHUTDOWN, inside usbh_kill_urb().
void read_done(void *arg, int result) {
  (void) arg;
  if (result == -USB_ERR_SHUTDOWN) {
    g_reading = false;
    return;
  }
  bool wake = result < 0;
  if (result > STATUS_BYTES) {  // alone, they only say that the line is quiet
    const uint32_t head = g_head;
    g.filled[head % BUFFERS].len = (uint32_t) result;
    g.filled[head % BUFFERS].at_ms = now_ms();
    if (head + 1 - g_tail < BUFFERS)
      g_head = head + 1;
    else
      g_overruns++;  // these are lost, like any the chip had no room for
    wake = true;
  }
  if (result < 0 || read_next() < 0) {
    // The task tries again, without holding up the interrupt.
    g_reading = false;
    g_bad_reads++;
    wake = true;
  } else {
    g_bad_reads = 0;
  }
  if (wake) {
    BaseType_t higher = pdFALSE;
    vTaskNotifyGiveFromISR(g.reader, &higher);
    portYIELD_FROM_ISR(higher);
  }
}

void on_packet(uint8_t *packet, uint16_t len) {
  void (*const sink)(uint8_t *, uint16_t) = g_sink;
  if (sink != nullptr) {
    sink(packet, len);
    return;
  }
  static Event event;  // the reader's task alone comes here
  if (packet[0] != 0x04 || len < 3 || len - 1u > sizeof(event.bytes))
    return;
  event.len = (uint16_t) (len - 1);
  memcpy(event.bytes, packet + 1, event.len);
  xQueueSend(g.events, &event, 0);
}

int send_locked(const uint8_t *bytes, uint16_t len, uint32_t patience_ms) {
  if (g_gone || g.hport == nullptr)
    return -USB_ERR_NOTCONN;
  uint8_t *out = g.buffers + BUFFERS * BUFFER;
  memcpy(out, bytes, len);
  usbh_bulk_urb_fill(&g.out_urb, g.hport, g.out, out, len, patience_ms, nullptr, nullptr);
  return usbh_submit_urb(&g.out_urb);
}

// On the reader's task: it must not wait behind a long packet while bytes come in.
bool on_resend(uint8_t from) {
  if (xSemaphoreTake(g.out_lock, 0) != pdTRUE)
    return false;
  const uint8_t cmd[5] = {0x01, 0x79, 0xFC, 1, from};
  const int err = send_locked(cmd, sizeof(cmd), 100);
  xSemaphoreGive(g.out_lock);
  return err >= 0;
}

void reader_task(void *arg) {
  (void) arg;
  g.reader = xTaskGetCurrentTaskHandle();
  while (!g_gone) {
    ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(10));
    while (g_tail != g_head) {
      const uint32_t tail = g_tail;
      const uint8_t *p = g.buffers + (tail % BUFFERS) * BUFFER;
      const uint32_t len = g.filled[tail % BUFFERS].len, at_ms = g.filled[tail % BUFFERS].at_ms;
      for (uint32_t i = 0; i < len; i += g.mps) {
        const uint32_t n = len - i < g.mps ? len - i : g.mps;
        if (n <= STATUS_BYTES)
          continue;
        if ((p[i + 1] & STATUS_OVERRUN) != 0)
          g_overruns++;
        g_bytes += n - STATUS_BYTES;
        g_line.feed(&p[i + STATUS_BYTES], n - STATUS_BYTES, at_ms);
      }
      g_tail = tail + 1;
    }
    if (!g.hport->connected)
      g_gone = true;
    if (!g_gone && !g_reading) {
      if (g_bad_reads != 0)
        vTaskDelay(pdMS_TO_TICKS(1));
      if (read_next() < 0)
        g_bad_reads++;
    }
  }
  g_open = false;
  if (g_reading)
    usbh_kill_urb(&g.in_urb);
  g_reading = false;
  g_running = false;
  vTaskDelete(nullptr);
}

int chip(uint8_t request, uint16_t value) {
  struct usb_setup_packet *setup = g.hport->setup;
  setup->bmRequestType = USB_REQUEST_DIR_OUT | USB_REQUEST_VENDOR | USB_REQUEST_RECIPIENT_DEVICE;
  setup->bRequest = request;
  setup->wValue = value;
  setup->wIndex = 0;
  setup->wLength = 0;
  return usbh_control_transfer(g.hport, setup, nullptr);
}

const char *attach(struct usbh_hubport *hport, uint8_t intf_index) {
  for (int i = 0; i < 300 && g_running; i++)
    vTaskDelay(pdMS_TO_TICKS(10));
  if (g_running)
    return "the task reading the one before it has not stopped";

  struct usbh_interface_altsetting *alt = &hport->config.intf[intf_index].altsetting[0];
  g.in = g.out = nullptr;
  for (uint8_t i = 0; i < alt->intf_desc.bNumEndpoints && i < CONFIG_USBHOST_MAX_ENDPOINTS; i++) {
    struct usb_endpoint_descriptor *ep = &alt->ep[i].ep_desc;
    if (USB_GET_ENDPOINT_TYPE(ep->bmAttributes) != USB_ENDPOINT_TYPE_BULK)
      continue;
    if ((ep->bEndpointAddress & 0x80) != 0)
      g.in = ep;
    else
      g.out = ep;
  }
  if (g.in == nullptr || g.out == nullptr)
    return "it has no pair of bulk endpoints";
  g.mps = USB_GET_MAXPACKETSIZE(g.in->wMaxPacketSize);
  if (g.mps <= STATUS_BYTES || g.mps > BUFFER)
    return "its packets have a size that makes no sense";

  if (g.buffers == nullptr)
    g.buffers = (uint8_t *) heap_caps_aligned_alloc(64, BUFFERS * BUFFER + SEND, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);
  if (g.out_lock == nullptr)
    g.out_lock = xSemaphoreCreateMutex();
  if (g.events == nullptr)
    g.events = xQueueCreate(4, sizeof(Event));
  if (g.buffers == nullptr || g.out_lock == nullptr || g.events == nullptr)
    return "there is no memory left for it";

  // A packet for the one before may still be waiting for its end.
  xSemaphoreTake(g.out_lock, portMAX_DELAY);
  g.hport = hport;
  g.in_urb = usbh_urb{};
  g.out_urb = usbh_urb{};
  g_head = g_tail = 0;
  g_bad_reads = 0;
  g_gone = false;
  xSemaphoreGive(g.out_lock);
  g_line.set_hooks({on_packet, on_resend});
  return nullptr;
}

const char *listen() {
  if (g_running)
    return nullptr;
  g_running = true;
  if (xTaskCreate(reader_task, "usb_bt_serial", 4096, nullptr, 6, &g.reader) != pdPASS) {
    g_running = false;
    return "the task that would read it could not be started";
  }
  return nullptr;
}

bool identify(SerialLine::Identity *who) {
  // Asked again, numbering is switched off first: had the reset not reached it, it could still be on.
  static const uint8_t ASK[] = {0x01, 0x7A, 0xFC, 1, 0, 0x01, 0x7E, 0xFC, 0};
  for (uint8_t i = 0; i < TRIES && !g_gone; i++) {
    g_line.listen();
    const uint8_t from = i == 0 ? 5 : 0;
    if (serial_send(&ASK[from], (uint16_t) (sizeof(ASK) - from)) < 0)
      return false;
    for (const uint32_t since = now_ms(); now_ms() - since < ANSWER_MS; vTaskDelay(pdMS_TO_TICKS(5)))
      if (g_line.identity(who))
        return true;
  }
  return false;
}

bool number() {
  static uint8_t epoch = (uint8_t) esp_random();
  static Event answer;
  for (uint8_t i = 0; i < TRIES && !g_gone; i++) {
    if (++epoch == 0)
      epoch = 1;
    while (xQueueReceive(g.events, &answer, 0) == pdTRUE) {
    }
    // The answer is already numbered, so the ear changes first.
    g_line.number(epoch, now_ms());
    const uint8_t cmd[5] = {0x01, (uint8_t) (OP_NUMBER & 0xFF), (uint8_t) (OP_NUMBER >> 8), 1, epoch};
    if (serial_send(cmd, sizeof(cmd)) < 0)
      return false;
    for (const uint32_t since = now_ms(); now_ms() - since < ANSWER_MS;) {
      if (xQueueReceive(g.events, &answer, pdMS_TO_TICKS(50)) != pdTRUE)
        continue;
      if (answer.len >= 6 && answer.bytes[0] == 0x0E && answer.bytes[3] == cmd[1] && answer.bytes[4] == cmd[2])
        return answer.bytes[5] == 0;
    }
  }
  return false;
}

}  // namespace

bool serial_chip(uint16_t vendor, uint16_t product) {
  return vendor == 0x0403 && (product == 0x6001 || product == 0x6015);
}

const char *serial_open(struct usbh_hubport *hport, uint8_t intf_index, SerialLine::Identity *who) {
  g_open = false;
  g_sink = nullptr;
  // Already read: only what is behind the chip starts again, and the toggles of its endpoints go on as they are.
  if (!g_running || g_gone || g.hport != hport) {
    const char *why = attach(hport, intf_index);
    if (why != nullptr)
      return why;
  }
  g_stuck = false;
  g_line.mute();

  chip(REQ_LATENCY, LATENCY_MS);  // some imitations do not have it
  if (chip(REQ_BAUD, BAUD_750000) < 0 || chip(REQ_FORMAT, FORMAT_8N1) < 0 || chip(REQ_FLOW, 0) < 0 ||
      chip(REQ_MODEM_LINES, LINES_RELEASED) < 0)
    return "its USB-serial chip refused its settings";
  const char *why = listen();
  if (why != nullptr)
    return why;

  chip(REQ_MODEM_LINES, RTS_ON);
  vTaskDelay(pdMS_TO_TICKS(RESET_MS));
  if (chip(REQ_MODEM_LINES, RTS_OFF) < 0)
    return "its USB-serial chip did not let go of the reset";
  vTaskDelay(pdMS_TO_TICKS(BOOT_MS));

  const uint32_t before = g_bytes;
  if (!identify(who)) {
    if (g_gone)
      return "it was unplugged";
    return g_bytes != before ? "what is behind this USB-serial chip talks, but not as a Bluetooth dongle"
                             : "nothing behind this USB-serial chip answers";
  }
  if (who->protocol < 2 || (who->flags & SerialLine::NUMBERS) == 0)
    return "its firmware is too old: version 2.0.0 is the first that makes up for lost bytes";
  if (!number())
    return "it did not number its packets when asked to";
  g_open = !g_gone;
  return g_gone ? "it was unplugged" : nullptr;
}

void serial_close() {
  g_open = false;
  g_sink = nullptr;
  g_line.mute();
}

bool serial_is_open(const struct usbh_hubport *hport) { return g_open && g.hport == hport; }

int serial_send(const uint8_t *packet, uint16_t len) {
  if (len > SEND)
    return -USB_ERR_INVAL;
  xSemaphoreTake(g.out_lock, portMAX_DELAY);
  const int err = send_locked(packet, len, SEND_MS);
  xSemaphoreGive(g.out_lock);
  if (err < 0 && !g_gone)
    g_stuck = true;
  return err;
}

int serial_next_event(uint8_t *event, size_t room, uint32_t patience_ms) {
  static Event next;  // one task asks at a time: the probe's
  if (xQueueReceive(g.events, &next, pdMS_TO_TICKS(patience_ms)) != pdTRUE || next.len > room)
    return -1;
  memcpy(event, next.bytes, next.len);
  return next.len;
}

void serial_give(void (*sink)(uint8_t *packet, uint16_t len)) { g_sink = sink; }

const char *serial_trouble() {
  if (g_gone)
    return "it was unplugged";
  if (!g_open)
    return nullptr;
  if (g_stuck)
    return "it takes nothing more";
  if (g_bad_reads > BAD_READS)
    return "it cannot be read any more";
  return g_line.trouble(now_ms());
}

void serial_unplugged() {
  if (g_running && g.hport != nullptr && !g.hport->connected)
    g_gone = true;
}

SerialCounts serial_counts() { return {g_line.gaps(), g_line.damaged(), g_overruns}; }

}  // namespace usb_bluetooth
}  // namespace esphome
