// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
//
// What client/main.cpp (PortallRetro) asks of a launcher, and nothing more: the same source is an app of Gil's
// launcher and the heart of this one. The names and numbers are those of the P4 Launcher's app interface; behind
// them, everything is retro.cpp.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

struct papp_manifest_t {
  uint32_t magic, sdk_version;
  const char *id, *name, *version;
  uint32_t main_stack;
};
#define PAPP_MANIFEST_MAGIC 0x50504150u
#define PAPP_SDK_VERSION 1u

// ── Results ───────────────────────────────────────────────────────────────
enum {
  PAPP_E_OK = 0, PAPP_E_TIMEOUT = -1, PAPP_E_EXIT = -2, PAPP_E_NOMEM = -3, PAPP_E_LIMIT = -4,
  PAPP_E_NOT_CONNECTED = -5, PAPP_E_REFUSED = -6, PAPP_E_RESET = -7, PAPP_E_ARG = -11, PAPP_E_UNSUPPORTED = -12,
  PAPP_E_IO = -13,
};
#define PAPP_WAIT_FOREVER 0xFFFFFFFFu

// ── Screen ────────────────────────────────────────────────────────────────
#define PAPP_RGB565(r, g, b) ((uint16_t)(((r) & 0xF8) << 8 | ((g) & 0xFC) << 3 | (b) >> 3))
enum { PAPP_PIXFMT_RGB565 = 1 };
enum { PAPP_SCALE_FIT, PAPP_SCALE_INTEGER, PAPP_SCALE_STRETCH, PAPP_SCALE_NONE };
struct papp_disp_info_t {
  uint16_t width, height;
  uint32_t reserved;          // quarter turns of the panel, then what it can do (bit 8: panel pictures)
};
struct papp_surface_cfg_t {
  uint16_t width, height;
  uint8_t format, scale, buffers;
  uint32_t reserved[1];       // bit 0: the panel itself
};
struct papp_touch_point_t {
  uint16_t x, y;
  uint8_t id;
};
struct papp_surface_t;
bool papp_disp_info(papp_disp_info_t *out);
papp_surface_t *papp_disp_surface_create(const papp_surface_cfg_t *cfg);
void papp_disp_surface_destroy(papp_surface_t *s);
void *papp_disp_lock(papp_surface_t *s, int *stride_px);
int papp_disp_present(papp_surface_t *s);
int papp_disp_touch(papp_surface_t *s, papp_touch_point_t *pts, int max);

// ── Pictures ──────────────────────────────────────────────────────────────
struct papp_if_codc_t {
  int (*jpeg_decode)(const void *jpg, size_t len, uint16_t *out, int stride_px, size_t out_size, uint16_t *w,
                     uint16_t *h);
};
const papp_if_codc_t *papp_codc();

// ── Sound ─────────────────────────────────────────────────────────────────
enum { PAPP_AUDIO_S16 = 1 };
struct papp_audio_cfg_t {
  uint32_t rate;
  uint8_t channels, format;
  uint16_t latency_ms;
};
struct papp_audio_stream_t;
papp_audio_stream_t *papp_audio_open(const papp_audio_cfg_t *cfg);
void papp_audio_close(papp_audio_stream_t *s);
int papp_audio_write(papp_audio_stream_t *s, const void *frames, size_t n, uint32_t ms);

// ── Pads ──────────────────────────────────────────────────────────────────
#define PAPP_MAX_PLAYERS 4
#define PAPP_BTN_A (1u << 0)
#define PAPP_BTN_B (1u << 1)
#define PAPP_BTN_X (1u << 2)
#define PAPP_BTN_Y (1u << 3)
#define PAPP_BTN_L1 (1u << 4)
#define PAPP_BTN_R1 (1u << 5)
#define PAPP_BTN_L2 (1u << 6)
#define PAPP_BTN_R2 (1u << 7)
#define PAPP_BTN_SELECT (1u << 8)
#define PAPP_BTN_START (1u << 9)
#define PAPP_BTN_L3 (1u << 10)
#define PAPP_BTN_R3 (1u << 11)
#define PAPP_BTN_HOME (1u << 12)
#define PAPP_BTN_MISC (1u << 13)
#define PAPP_BTN_UP (1u << 16)
#define PAPP_BTN_DOWN (1u << 17)
#define PAPP_BTN_LEFT (1u << 18)
#define PAPP_BTN_RIGHT (1u << 19)
struct papp_gamepad_t {
  uint8_t connected, reserved;
  uint16_t vid, pid, reserved2;
  uint32_t buttons;
  int16_t lx, ly, rx, ry;     // +y down
  uint16_t lt, rt;            // 0..65535
  char name[24];
};
bool papp_input_gamepad(int player, papp_gamepad_t *out);

// ── Network ───────────────────────────────────────────────────────────────
enum { PAPP_AF_INET = 4 };
enum { PAPP_SOCK_TCP = 1, PAPP_SOCK_UDP = 2 };
enum { PAPP_SO_NODELAY = 1, PAPP_SO_KEEPALIVE = 2, PAPP_SO_BROADCAST = 3, PAPP_SO_REUSEADDR = 6 };
struct papp_addr_t {
  uint8_t family, reserved;
  uint16_t port;
  uint8_t ip[16];
};
struct papp_net_info_t {
  uint8_t state;
  int8_t rssi;
  uint8_t channel;
  char ssid[33];
  uint8_t mac[6], ip[4], mask[4], gateway[4];
};
struct papp_sock_t;
struct papp_if_net_t {
  void (*info)(papp_net_info_t *out);
  int (*up)(uint32_t ms);
  papp_sock_t *(*socket)(int type, int *err);
  int (*bind)(papp_sock_t *s, uint16_t port);
  int (*listen)(papp_sock_t *s, int backlog);
  papp_sock_t *(*accept)(papp_sock_t *s, papp_addr_t *from, uint32_t ms, int *err);
  int (*send)(papp_sock_t *s, const void *buf, size_t len, uint32_t ms);
  int (*recv)(papp_sock_t *s, void *buf, size_t len, uint32_t ms);       // 0: the other side closed
  int (*sendto)(papp_sock_t *s, const void *buf, size_t len, const papp_addr_t *to);
  int (*set_opt)(papp_sock_t *s, int opt, int value);
  void (*close)(papp_sock_t *s);
};
const papp_if_net_t *papp_net();

// ── The rest ──────────────────────────────────────────────────────────────
enum { PAPP_MEM_FAST = 1, PAPP_MEM_DMA = 2, PAPP_MEM_LARGE = 4 };
void *papp_alloc(size_t size, uint32_t kind, size_t align);
void papp_free(void *p);

struct papp_queue_t;
papp_queue_t *papp_queue_create(unsigned n, unsigned item_size);
void papp_queue_destroy(papp_queue_t *q);
bool papp_queue_send(papp_queue_t *q, const void *item, uint32_t ms);
bool papp_queue_recv(papp_queue_t *q, void *item, uint32_t ms);
unsigned papp_queue_count(papp_queue_t *q);

enum { PAPP_PRIO_LOW, PAPP_PRIO_NORMAL, PAPP_PRIO_HIGH };
struct papp_thread_cfg_t {
  const char *name;
  uint32_t stack_size;
  uint8_t prio;
  int8_t core;                // -1: whichever is free
  uint16_t flags;
};
struct papp_thread_t;
papp_thread_t *papp_thread_create(int (*fn)(void *), void *arg, const papp_thread_cfg_t *cfg);
bool papp_thread_join(papp_thread_t *t, uint32_t ms, int *result);

int64_t papp_time_us();
void papp_delay_ms(uint32_t ms);
bool papp_exit_requested();
void papp_log(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
void papp_ui_message(const char *title, const char *text);
