// SPDX-License-Identifier: MIT
// Copyright (c) 2024-2026 youkorr
// Part of PortallGames: https://github.com/youkorr/esphome_esp-video
//
// PortallGames 0.1.0, adapted from Portall. TCP 5010.
// Wire format (components/portall/udisp_send.py is the one definition):
//   in:  16-byte header <HBBHHHHI: crc, type, cmd, x, y, w, h,
//        packed = frame id | payload length << 10, then the payload.
//        type 3 a JPEG rectangle at x,y; 0x10 PCM (w = channels, 0 = mono;
//        h = rate, 0 = 48000); 0xFF a heartbeat with no payload.
//   out: 'T' count, then id, x16, y16 per finger (little-endian);
//        'S' 1 awake; 'C' 16 (colour depth); 'A' kHz, 50 Hz steps.
//
// Ways back to the launcher: the launcher's own HOME (or Select + Start held),
// three fingers held 1.5 s while a picture shows, and the button on the
// waiting screen.

#include <papp/papp.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "glyphs.h"
#ifdef PG_PAD
#include "team.h"
#endif
#ifdef PG_ONE
#include "pg_time.h"
#include "fast.h"
#include "pg_clock.h"
#endif


#ifdef PG_RETRO
#define PG_NAME "PortallRetro"
#else
#define PG_NAME "PortallGames"
#endif

extern "C" {
__attribute__((section(".papp_manifest"),
               used)) extern const papp_manifest_t __papp_manifest = {
    .magic = PAPP_MANIFEST_MAGIC,
    .sdk_version = PAPP_SDK_VERSION,
#if defined(PG_RETRO)
    .id = "youkorr.portallretro",
    .name = "PortallRetro",
#elif defined(PG_AUTO) && !defined(PG_ONE)
    .id = "game.portallauto",
    .name = "PortallAuto",
#elif defined(PG_PAD) && !defined(PG_ONE)
    .id = "game.portallpad",
    .name = "PortallPad",
#elif defined(PG_ONE)
    .id = "youkorr.portallgames",
    .name = "PortallGames",
#else
    .id = "game.portallgames",
    .name = "PortallGames",
#endif
    .version = PAPP_APP_VERSION,
    .main_stack = 16384};
}

#ifdef PG_AUTO
static uint16_t PORT = 5011;
static char panel_id[9];
// The add-on connects at the first of these it hears.
static const int64_t ANNOUNCE_US = 300000;
static void announce(const papp_if_net_t *net, papp_sock_t *udp) {
  papp_net_info_t info{};
  net->info(&info);
  const auto *m = info.mac;
  snprintf(panel_id,sizeof panel_id,"%02X%02X%02X%02X",m[2],m[3],m[4],m[5]);
  if (!udp || !info.ip[0] || !strcmp(panel_id,"00000000")) return;
  papp_addr_t dst{};
  dst.family=PAPP_AF_INET;
  dst.port=15062;
  memset(dst.ip,255,4);
  char msg[40];
  int len=snprintf(msg,sizeof msg,"PG1 PAD %s %u",panel_id,(unsigned)PORT);
  net->sendto(udp,msg,len,&dst);
}
#elif defined(PG_PAD)
static const uint16_t PORT = 5011;
#else
static const uint16_t PORT = 5010;
#endif
static const int HEADER = 16;
static const uint8_t TYPE_JPEG = 3, TYPE_PCM = 0x10, TYPE_END = 0xFF;
static const size_t PAYLOAD_MAX = 1u << 20;   // a whole panel is under 300 KiB
static const int32_t SILENCE_US = 30000000;    // the add-on beats every 3 s
static const int64_t EXIT_HOLD_US = 1500000;  // three fingers, as long as this
static const int64_t PRESENT_US = 16000;      // without a window: one present a frame

// ── Screen ──────────────────────────────────────────────────────────────
static papp_disp_info_t disp;
static papp_surface_t *surface;
static uint16_t *fb;  // the surface's own pixels: decoded straight into
static int stride;
// Two buffers, because the launcher then presents in a task of its own and
// returns at once: the next picture decodes while the last one is copied to
// the panel (with one, present() blocks for the copy and a vsync, ~38 ms on a
// Waveshare 7B). The buffer handed back after a present holds the picture of
// two presents ago, so anything that does not cover the whole screen first
// brings it up to date from the one just shown.
static uint16_t *shown;
static bool fresh = true;
static int W, H;

// Panel surfaces (launcher DISP v6, papp_disp_info_t.panel_rot / caps, which
// older SDK headers call reserved): with three framebuffers the launcher lets
// a surface of the display's size be the panel itself. lock() then hands out a
// framebuffer, the JPEG engine decodes straight into it and present() flips to
// it: no PPA copy (21-26 ms a picture on a Waveshare 7B). The pictures must
// come turned for the panel, which only the add-on can do cheaply, so this is
// used once the add-on agreed ('O'), and only at the display's own size.
static const uint32_t SURF_PANEL = 1u << 0;    // papp_surface_cfg_t.flags
static int panel_turn() { return disp.reserved & 0xff; }
// A panel turned by a quarter has a bit of its own, and its surface is upright.
static bool quarter() { return panel_turn() & 1; }
static bool launcher_panels() { return disp.reserved >> 8 & (quarter() ? 2 : 1); }
static int panel_w() { return quarter() ? disp.height : disp.width; }
static int panel_h() { return quarter() ? disp.width : disp.height; }
static bool panel_mode;     // the add-on sends panel pictures this session
static bool panel_surface;  // the surface is the panel itself

// The surface is the size of the pictures, which is the panel's unless the
// add-on renders smaller (render_width / render_height on this screen): the
// launcher's PPA then scales it up as it presents, for nothing. Decoding is
// what bounds full motion here (~50 ms for a whole 1024x600 picture on a
// Waveshare 7B whatever the quality), and a quarter of the pixels is a
// quarter of that.
static bool make_surface(int w, int h) {
  if (surface)
    papp_disp_surface_destroy(surface);
  W = w;
  H = h;
  papp_surface_cfg_t cfg{};
  cfg.width = (uint16_t)W;
  cfg.height = (uint16_t)H;
  cfg.format = PAPP_PIXFMT_RGB565;
  cfg.scale = (W == disp.width && H == disp.height) ? PAPP_SCALE_NONE
                                                     : PAPP_SCALE_STRETCH;
  cfg.buffers = 2;
  panel_surface = panel_mode && launcher_panels() && W == panel_w() && H == panel_h();
  if (panel_surface) {
    cfg.reserved[0] = SURF_PANEL;
    cfg.scale = PAPP_SCALE_NONE;
  }
  surface = papp_disp_surface_create(&cfg);
  if (!surface)
    return false;
  fb = (uint16_t *)papp_disp_lock(surface, &stride);
  shown = NULL;
  fresh = true;
  return fb != NULL;
}
static bool open_screen() {
  return papp_disp_info(&disp) && make_surface(disp.width, disp.height);
}
static void make_fresh() {
  if (fresh || !shown || shown == fb)
    return;
  for (int y = 0; y < H; y++)
    memcpy(fb + y * stride, shown + y * stride, (size_t)W * 2);
  fresh = true;
}
static void draw_stats();
static void present() {
  draw_stats();
  papp_disp_present(surface);
  shown = fb;
  fb = (uint16_t *)papp_disp_lock(surface, &stride);
  fresh = fb == shown;
}
static void fill(int x, int y, int w, int h, uint16_t c) {
  if (x < 0) { w += x; x = 0; }
  if (y < 0) { h += y; y = 0; }
  if (x + w > W) w = W - x;
  if (y + h > H) h = H - y;
  if (x == 0 && y == 0 && w == W && h == H)
    fresh = true;  // everything is about to be drawn
  else
    make_fresh();
  for (int j = 0; j < h; j++) {
    uint16_t *row = fb + (y + j) * stride + x;
    for (int i = 0; i < w; i++)
      row[i] = c;
  }
}
static uint16_t blend(uint16_t bg, uint16_t fg, unsigned a) {  // a 0..15
  unsigned r = ((fg >> 11) * a + (bg >> 11) * (15 - a)) / 15;
  unsigned g = (((fg >> 5) & 63) * a + ((bg >> 5) & 63) * (15 - a)) / 15;
  unsigned b = ((fg & 31) * a + (bg & 31) * (15 - a)) / 15;
  return (uint16_t)(r << 11 | g << 5 | b);
}
// Draws s with its baseline at y; returns the width drawn.
static int text(int x, int y, const char *s, bool large, uint16_t color,
                bool measure = false) {
  const glyph_t *font = large ? font_large : font_small;
  const uint8_t *bits = large ? font_large_bits : font_small_bits;
  if (!measure)
    make_fresh();
  int start = x;
  for (; *s; s++) {
    unsigned c = (unsigned char)*s;
    if (c < 32 || c > 126)
      c = '?';
    const glyph_t &g = font[c - 32];
    if (!measure) {
      for (int j = 0; j < g.h; j++)
        for (int i = 0; i < g.w; i++) {
          unsigned n = (unsigned)j * g.w + i;
          unsigned a = bits[g.offset + n / 2];
          a = (n & 1) ? (a & 15) : (a >> 4);
          int px = x + i, py = y + g.top + j;
          if (a && px >= 0 && px < W && py >= 0 && py < H) {
            uint16_t *p = fb + py * stride + px;
            *p = blend(*p, color, a);
          }
        }
    }
    x += g.advance;
  }
  return x - start;
}
static void centred(int y, const char *s, bool large, uint16_t color) {
  text((W - text(0, 0, s, large, 0, true)) / 2, y, s, large, color);
}

// ── Waiting screen ──────────────────────────────────────────────────────
static const uint16_t BG = PAPP_RGB565(16, 20, 28), INK = 0xFFFF,
                      FAINT = PAPP_RGB565(150, 160, 175),
                      ACCENT = PAPP_RGB565(56, 132, 255);
static int button_x, button_y, button_w, button_h;

static void ipv4_text(const papp_if_net_t *net, char *out, size_t n) {
  papp_net_info_t info{};
  net->info(&info);
  snprintf(out, n, "%u.%u.%u.%u", info.ip[0], info.ip[1], info.ip[2],
           info.ip[3]);
}
#if defined(PG_PAD) && !defined(PG_ONE)
// Legacy diagnostic panel. Prefer an identified device over board buttons.
static int selected_pad(papp_gamepad_t &out) {
  int slot=-1, best=0;
  out={};
  for(int i=0; i<PAPP_MAX_PLAYERS; ++i) {
    papp_gamepad_t p{};
    if(!papp_input_gamepad(i,&p)) continue;
    int score=(p.vid || p.pid) ? 2 : 1;
    if(score>best) { out=p; slot=i; best=score; }
    if(best==2) break;
  }
  return slot;
}
#endif
static void waiting_screen(const papp_if_net_t *net, const char *status) {
  fill(0, 0, W, H, BG);
  char ip[20], line[96];
  ipv4_text(net, ip, sizeof ip);
#ifdef PG_ONE
  (void)status;
  const uint16_t cyan = PAPP_RGB565(0, 224, 240);
  fill(W/2-25, H/10-6, 50, 5, cyan);
  centred(H*21/100, PG_NAME " " PAPP_APP_VERSION, W >= 640 && H >= 360, INK);
  centred(H*32/100, !strcmp(ip, "0.0.0.0") ? "Wi-Fi  ..." : "Wi-Fi  /  LAN  ...", false, FAINT);
  snprintf(line, sizeof line, "ID   %s", panel_id);
  centred(H*47/100, line, W >= 480 && H >= 360, cyan);
  snprintf(line, sizeof line, "%s:%u    /    %dx%d", ip, (unsigned)PORT, W, H);
  centred(H*57/100, line, false, FAINT);
  uint8_t reports[PG_REPORT_SIZE];
  pg_report(reports,true);
  snprintf(line,sizeof line,"P1 %c     P2 %c     P3 %c     P4 %c",
           reports[1]&1?'+':'-', reports[1]&2?'+':'-', reports[1]&4?'+':'-', reports[1]&8?'+':'-');
  if (H >= 400) centred(H*66/100,line,false,INK);
#else
  int y = H / 6;
#ifdef PG_PAD
#ifdef PG_AUTO
  snprintf(line,sizeof line,"PortallAuto   ID %s",panel_id);
  if(H<440) y=0;
  centred(y+40,line,W>=720,INK);
#else
  centred(y+40,"PortallPad 0.6.1",true,INK);
#endif
  papp_gamepad_t pad{};
  int slot=selected_pad(pad);
  if(slot<0) centred(y+90,"No controller reported by launcher",false,FAINT);
  else {
    snprintf(line,sizeof line,"P%d   %04X:%04X   %.23s",slot+1,(unsigned)pad.vid,(unsigned)pad.pid,pad.name);
    centred(y+90,line,false,INK);
  }
  snprintf(line,sizeof line,"BTN %08lX    LT %u    RT %u",(unsigned long)pad.buttons,(unsigned)pad.lt,(unsigned)pad.rt);
  centred(y+142,line,false,ACCENT);
  snprintf(line,sizeof line,"L  %d  %d      R  %d  %d",pad.lx,pad.ly,pad.rx,pad.ry);
  centred(y+178,line,false,INK);
#ifdef PG_AUTO
  snprintf(line,sizeof line,"%s:%u   LCD %ux%u",ip,(unsigned)PORT,
           (unsigned)disp.width,(unsigned)disp.height);
  (void)status;
#else
  snprintf(line,sizeof line,"%s   /   %s:%u",status,ip,(unsigned)PORT);
#endif
  centred(y+(H<440?209:238),line,false,FAINT);
#else
  centred(y + 40, PG_NAME, true, INK);
  centred(y + 90, "Batocera  /  Waiting for Unraid", false,
          FAINT);
  snprintf(line, sizeof line, "host: %s    port: %u", ip, PORT);
  centred(y + 150, line, true, ACCENT);
  snprintf(line, sizeof line,
           "Use this IP on Unraid   /   LCD %d x %d",
           W, H);
  centred(y + 200, line, false, FAINT);
  centred(y + 228, status, false, INK);
  centred(y+254,"Bluetooth: Launcher  /  Y: Menu - Game",false,ACCENT);
#endif
#endif
  button_w = W / 3 < 260 ? 260 : W / 3;
  button_h = 64;
  button_x = (W - button_w) / 2;
  button_y = H - button_h - H / 10;
  fill(button_x, button_y, button_w, button_h, PAPP_RGB565(44, 52, 66));
#ifdef PG_ONE
  const char *back = "<  Launcher";
#else
  const char *back = "Back to the launcher";
#endif
  text(button_x + (button_w - text(0, 0, back, false, 0, true)) / 2,
       button_y + 40, back, false, INK);
#ifdef PG_ONE
  if (H >= 420 && W >= 580)
    centred(H - 18, "L + R    /    II", false, FAINT);
#else
  centred(H - 18,
          "Or hold three fingers on the screen, or press HOME. "
          "Four fingers: measurements",
          false, FAINT);
#endif
  present();
}
static bool button_pressed() {
  papp_touch_point_t p[1];
  if (papp_disp_touch(surface, p, 1) < 1)
    return false;
  return p[0].x >= button_x && p[0].x < button_x + button_w &&
         p[0].y >= button_y && p[0].y < button_y + button_h;
}

// ── Sound ───────────────────────────────────────────────────────────────
static papp_audio_stream_t *audio;
static unsigned audio_rate, audio_channels;
static void play(const uint8_t *pcm, size_t len, unsigned channels,
                 unsigned rate) {
  if (!audio || rate != audio_rate || channels != audio_channels) {
    if (audio)
      papp_audio_close(audio);
    papp_audio_cfg_t c{};
    c.rate = rate;
    c.channels = (uint8_t)channels;
    c.format = PAPP_AUDIO_S16;
    c.latency_ms = 200;  // a Wi-Fi hiccup is longer than the default 100
    audio = papp_audio_open(&c);
    audio_rate = rate;
    audio_channels = channels;
    if (!audio)
      return;
  }
  // Never wait: sound that does not fit is sound whose moment has passed,
  // and the picture must not stop for it.
  papp_audio_write(audio, pcm, len / (2 * channels), 0);
}

// ── Measurements ────────────────────────────────────────────────────────
// Shown on the screen while four fingers have switched them on, because the
// add-on's stats only see the network from its side: they cannot say whether
// the board's time goes to the decoder, the display or the link.
static struct {
  int64_t decode_us, present_us;
  uint32_t bytes;  // 32 bits: the reader adds to it, and RV32 has no 64-bit atomics
  uint32_t decodes, decoded_px, presents, dropped;
} stat;
static bool show_stats = false;
static char stats_line[160];
static int64_t stats_since;

static void stats_tick(int64_t now, unsigned queued) {
  if (now - stats_since < 1000000)
    return;
  double s = (now - stats_since) / 1e6;
  const uint32_t bytes = __atomic_exchange_n(&stat.bytes, 0, __ATOMIC_RELAXED);
  snprintf(stats_line,sizeof stats_line,"%.1ffps %.0fK Q%u D%u",
           stat.presents/s,bytes/1024.0/s,queued,(unsigned)stat.dropped);
  papp_log(PG_NAME ": %s", stats_line);
  stat.decode_us = stat.present_us = 0;
  stat.decodes = stat.decoded_px = stat.presents = stat.dropped = 0;
  stats_since = now;
}
static void draw_stats() {
  if (!show_stats || !stats_line[0] || panel_surface)  // it would be upside down
    return;
  make_fresh();
  fill(0, 0, text(0, 0, stats_line, false, 0, true) + 16, 30, 0);
  text(8, 22, stats_line, false, 0xFFE0);
}

// ── Pictures ────────────────────────────────────────────────────────────
static const papp_if_codc_t *codec;
static unsigned refused;
static bool draw_jpeg(const uint8_t *jpg, size_t len, int x, int y, int w,
                      int h) {
  if (x < 0 || y < 0 || w <= 0 || h <= 0 || x + w > W || y + h > H)
    return false;
  bool whole = x == 0 && y == 0 && w == W && h == H;
  if (!whole)
    make_fresh();
  uint16_t *out = fb + y * stride + x;
  size_t room = ((size_t)(H - y) * stride - x) * 2;
  uint16_t dw = 0, dh = 0;
  int64_t t = papp_time_us();
  int rc = codec->jpeg_decode(jpg, len, out, stride, room, &dw, &dh);
  stat.decode_us += papp_time_us() - t;
  stat.decodes++;
  stat.decoded_px += (uint32_t)w * h;
  if (rc != PAPP_E_OK || dw != w || dh != h) {
    if (!refused++)
      papp_log(PG_NAME ": a %dx%d picture was not decoded (%d)", w, h, rc);
    return false;
  }
  if (whole)
    fresh = true;
  return true;
}

// ── Touch out ───────────────────────────────────────────────────────────
static uint8_t last_touch[2 + 5 * 5];
static size_t last_touch_len;
// A Wi-Fi link full of pictures can hold an answer back for a second (a lost
// packet is only sent again after that long): the game waits for it. Giving up
// after 200 ms closed the session and the player was back in the menu. Less
// than the 6 s after which the add-on gives up.
static const int64_t PATIENCE_US = 5000000;
static bool sending_over;  // atomic: the session ends, wait for nothing more
static bool send_now(const papp_if_net_t *net, papp_sock_t *s,
                     const void *data, size_t len) {
  const uint8_t *p = (const uint8_t *)data;
  const int64_t since = papp_time_us();
  while (len) {
    int n = net->send(s, p, len, 100);
    if ((n == PAPP_E_TIMEOUT || n == PAPP_E_NOMEM) && papp_time_us() - since < PATIENCE_US &&
        !__atomic_load_n(&sending_over, __ATOMIC_ACQUIRE)) {
      if (n == PAPP_E_NOMEM)
        papp_delay_ms(5);
      continue;
    }
    if (n <= 0) {
      papp_log(PG_NAME ": an answer could not leave (%d) after %d ms", n,
               (int)((papp_time_us() - since) / 1000));
      return false;
    }
    p += n;
    len -= (size_t)n;
  }
  return true;
}
// Answers, pads and touches leave from a thread of their own: lwIP takes a
// send in its turn behind the packets just received, and the next picture
// waited for that. One queue, so everything still leaves in order.
struct Outgoing {
  uint8_t len;  // 0: the session ends
  bool fast;    // a datagram: lost or too late, the next one says it again
#ifdef PG_ONE
  uint8_t data[PG_FAST_SIZE];
#else
  uint8_t data[83];
#endif
};
static struct {
  const papp_if_net_t *net;
  papp_sock_t *sock;
  papp_sock_t *udp;  // the datagrams, NULL without
  papp_addr_t to;
  papp_queue_t *q;  // NULL: no thread, sends go straight out
  papp_thread_t *thread;
  bool failed;  // atomic
} outbox;
static int sender_main(void *) {
  Outgoing m;
  while (papp_queue_recv(outbox.q, &m, PAPP_WAIT_FOREVER) && m.len)
    if (m.fast)
      outbox.net->sendto(outbox.udp, m.data, m.len, &outbox.to);
    else if (!__atomic_load_n(&outbox.failed, __ATOMIC_ACQUIRE) &&
        !send_now(outbox.net, outbox.sock, m.data, m.len))
      __atomic_store_n(&outbox.failed, true, __ATOMIC_RELEASE);
  return 0;
}
static void outbox_open(const papp_if_net_t *net, papp_sock_t *s) {
  outbox.net = net;
  outbox.sock = s;
  outbox.failed = false;
  outbox.q = papp_queue_create(12, sizeof(Outgoing));
  if (!outbox.q)
    return;
  papp_thread_cfg_t cfg{};
  cfg.name = "portall_tx";
  cfg.stack_size = 4096;
  cfg.prio = PAPP_PRIO_HIGH;
  cfg.core = -1;
  outbox.thread = papp_thread_create(sender_main, NULL, &cfg);
  if (!outbox.thread) {
    papp_queue_destroy(outbox.q);
    outbox.q = NULL;
  }
}
static void outbox_close() {
  __atomic_store_n(&sending_over, true, __ATOMIC_RELEASE);
  if (!outbox.q)
    return;
  Outgoing end{};
  papp_queue_send(outbox.q, &end, PAPP_WAIT_FOREVER);
  papp_thread_join(outbox.thread, PAPP_WAIT_FOREVER, NULL);
  papp_queue_destroy(outbox.q);
  outbox.q = NULL;
}
static bool send_all(const papp_if_net_t *net, papp_sock_t *s,
                     const void *data, size_t len) {
  Outgoing m;
  if (!outbox.q || !len || len > sizeof m.data)
    return send_now(net, s, data, len);
  m.len = (uint8_t)len;
  m.fast = false;
  memcpy(m.data, data, len);
  const int64_t since = papp_time_us();
  while (!__atomic_load_n(&outbox.failed, __ATOMIC_ACQUIRE)) {
    if (papp_queue_send(outbox.q, &m, 50))
      return true;
    if (papp_exit_requested() || papp_time_us() - since > PATIENCE_US)
      break;
  }
  return false;
}
#ifdef PG_ONE
// Never waits: what does not leave now is in the next datagram.
static void send_fast(PgFast &fast, const uint8_t *report) {
  Outgoing m;
  m.len = PG_FAST_SIZE;
  m.fast = true;
  fast.encode(m.data, report);
  if (outbox.q)
    papp_queue_send(outbox.q, &m, 0);
  else
    outbox.net->sendto(outbox.udp, m.data, m.len, &outbox.to);
}
#endif
// An answer lost on the Wi-Fi leaves again once three later packets have got
// through (lwIP's fast retransmit), else after a second. The pad's state is
// that packet: sent every 250 ms, it left the picture of a Tab5 standing for
// 0.7 s. So it goes out more often after an answer, and as fast as a moving
// stick when the next picture is late.
// By UDP the next datagram brings back a lost answer: they go on for longer.
static int64_t pad_pause(int64_t since_answer) {
  return since_answer < 40000 ? 20000 : since_answer < 600000 ? 8000 :
         outbox.udp && since_answer < 6000000 ? 30000 : 250000;
}
// The last places are kept for the answers to the pictures in flight: a pad
// state stays behind and leaves later, as it is then.
static bool outbox_busy() { return outbox.q && papp_queue_count(outbox.q) >= 9; }
// Sends the fingers when they changed; returns how many are down.
static int touches(const papp_if_net_t *net, papp_sock_t *s, bool *failed) {
  papp_touch_point_t p[5];
  int n = papp_disp_touch(surface, p, 5);
  if (n < 0)
    n = 0;
  uint8_t msg[sizeof last_touch];
  size_t at = 0;
  msg[at++] = 'T';
  msg[at++] = (uint8_t)n;
  for (int i = 0; i < n; i++) {
    // The add-on maps contacts from the panel's own size, whatever it
    // renders at.
    p[i].x = (uint16_t)(p[i].x);
    p[i].y = (uint16_t)(p[i].y);
    msg[at++] = p[i].id;
    msg[at++] = (uint8_t)(p[i].x & 0xFF);
    msg[at++] = (uint8_t)(p[i].x >> 8);
    msg[at++] = (uint8_t)(p[i].y & 0xFF);
    msg[at++] = (uint8_t)(p[i].y >> 8);
  }
  // A finger resting still says the same thing fifty times a second.
  if (at != last_touch_len || memcmp(msg, last_touch, at)) {
    memcpy(last_touch, msg, at);
    last_touch_len = at;
    if (!send_all(net, s, msg, at))
      *failed = true;
  }
  return n;
}

// ── One session with the add-on ─────────────────────────────────────────
// Two threads, because one cannot keep up: while the main thread decodes a
// picture and waits for the display, nothing would read the socket, the
// board's TCP window fills and the add-on waits ("panel wait" in its stats).
// The reader only reads: whole packets go into SLOTS buffers, in order, and
// the main thread decodes, draws, plays and sends the touches meanwhile.
// Sound has small buffers of its own: it never takes a picture's place.
static const int SLOTS = 4, SOUNDS = 4, ITEMS = SLOTS + SOUNDS;
static const size_t SOUND_MAX = 8192;
struct Item {
  uint8_t slot, type;  // type CLOSED: the reader stopped (closed or failed)
  uint16_t x, y, w, h;
  uint32_t len;
#ifdef PG_ONE
  PgTimes times;
  uint16_t stamp;  // when the game drew it, 0: not said (pg_clock.h)
  int64_t drawn;
#endif
};
static const uint8_t CLOSED = 0xEE;
static uint8_t *slot_mem[ITEMS];
struct Reader {
  const papp_if_net_t *net;
  papp_sock_t *sock;
  papp_queue_t *free_q[2], *ready_q;  // free: the large buffers, the small ones
  bool stop;  // atomic
#ifdef PG_ONE
  uint32_t team;
  uint32_t window;  // the add-on offered two pictures in flight
  uint32_t panel;   // the add-on offered panel pictures
  uint32_t turned;  // and those of a panel turned by a quarter
  uint32_t fast;    // the add-on's offer of answers by UDP, 0 without
  uint32_t fast_heard;  // it receives them
  uint32_t clock;   // the add-on's offer of a clock and its rule, 0 without
  uint32_t received;  // pictures that have arrived whole
#endif
  uint32_t heard;  // atomic, papp_time_us() cut to 32 bits: RV32 reads 64 in two halves
};

static void give_back(Reader *r, uint8_t slot) {
  papp_queue_send(r->free_q[slot >= SLOTS], &slot, 0);
}

// Reads exactly len bytes into to (NULL: drops them). False: closed, failed
// or told to stop.
static bool read_exact(Reader *r, uint8_t *to, size_t len) {
  uint8_t sink[1024];
  while (len) {
    if (__atomic_load_n(&r->stop, __ATOMIC_ACQUIRE))
      return false;
    size_t want = to ? len : (len < sizeof sink ? len : sizeof sink);
    int n = r->net->recv(r->sock, to ? to : sink, want, 100);
    if (n == PAPP_E_TIMEOUT)
      continue;
    if (n <= 0)  // 0: the add-on closed; below: the link failed
      return false;
    __atomic_store_n(&r->heard, (uint32_t)papp_time_us(), __ATOMIC_RELAXED);
    if (to)
      to += n;
    len -= (size_t)n;
    __atomic_add_fetch(&stat.bytes, (uint32_t)n, __ATOMIC_RELAXED);
  }
  return true;
}
static int reader_main(void *arg) {
  Reader *r = (Reader *)arg;
  uint8_t header[HEADER];
  while (read_exact(r, header, HEADER)) {
    Item it{};
    it.type = header[2];
    it.x = (uint16_t)(header[4] | header[5] << 8);
    it.y = (uint16_t)(header[6] | header[7] << 8);
    it.w = (uint16_t)(header[8] | header[9] << 8);
    it.h = (uint16_t)(header[10] | header[11] << 8);
    uint32_t packed = header[12] | header[13] << 8 |
                      (uint32_t)header[14] << 16 | (uint32_t)header[15] << 24;
    it.len = packed >> 10;
#ifdef PG_ONE
    if (pg_team_request(header)) __atomic_store_n(&r->team,1,__ATOMIC_RELEASE);
    if (pg_window_offer(header)) __atomic_store_n(&r->window,1,__ATOMIC_RELEASE);
    if (pg_panel_offer(header)) __atomic_store_n(&r->panel,1,__ATOMIC_RELEASE);
    if (pg_turned_offer(header)) __atomic_store_n(&r->turned,1,__ATOMIC_RELEASE);
    if (const uint32_t offer=pg_fast_offer(header)) __atomic_store_n(&r->fast,offer,__ATOMIC_RELEASE);
    if (pg_fast_heard(header)) __atomic_store_n(&r->fast_heard,1,__ATOMIC_RELEASE);
    if (const uint32_t offer=pg_clock_offer(header)) __atomic_store_n(&r->clock,offer,__ATOMIC_RELEASE);
    if (it.type == TYPE_JPEG && header[3] == 0xd1) {
      it.times.active = true;
      it.times.id = (uint16_t)(packed & 1023);
      it.times.header = r->heard;
      it.stamp = (uint16_t)(header[0] | header[1] << 8);
    }
#endif
    if (it.type == TYPE_PCM && (it.w != 2 || it.h != 48000 || it.len % 4)) break;
    if (!it.len || it.type == TYPE_END)
      continue;  // a heartbeat, or nothing
    if (it.len > PAYLOAD_MAX || (it.type != TYPE_JPEG && it.type != TYPE_PCM)) {
      if (!read_exact(r, NULL, it.len))  // not ours, or too big: step over
        break;
      continue;
    }
    uint8_t slot;
    bool got = false;
    papp_queue_t *from = r->free_q[it.type == TYPE_PCM && it.len <= SOUND_MAX];
    while (!__atomic_load_n(&r->stop, __ATOMIC_ACQUIRE) && !(got = papp_queue_recv(from, &slot, 100)))
      ;
    if (!got)
      break;
    if (!read_exact(r, slot_mem[slot], it.len)) {
      give_back(r, slot);
      break;
    }
#ifdef PG_ONE
    if (it.times.active)
      it.times.payload = r->heard;
    if (it.type == TYPE_JPEG)
      __atomic_add_fetch(&r->received, 1, __ATOMIC_RELEASE);
#endif
    it.slot = slot;
    papp_queue_send(r->ready_q, &it, PAPP_WAIT_FOREVER);
  }
  Item end{};
  end.type = CLOSED;
  papp_queue_send(r->ready_q, &end, PAPP_WAIT_FOREVER);
  return 0;
}

// Returns true when the app should end (HOME, or three fingers).
static bool serve(const papp_if_net_t *net, papp_sock_t *s,
                  [[maybe_unused]] const papp_addr_t &peer) {
  __atomic_store_n(&sending_over, false, __ATOMIC_RELEASE);
  net->set_opt(s, PAPP_SO_NODELAY, 1);
  net->set_opt(s, PAPP_SO_KEEPALIVE, 10);
  // What a Portall panel says first: awake, 16-bit colour, sound at 48 kHz.
#ifdef PG_AUTO
  // Logical landscape resolution reported by the installed launcher.
  const uint8_t hello[] = {'P','G','2', uint8_t(disp.width), uint8_t(disp.width >> 8),
                           uint8_t(disp.height), uint8_t(disp.height >> 8)};
#else
  const uint8_t hello[] = {'S', 1, 'C', 16, 'A', 48, 0};
#endif
  if (!send_all(net, s, hello, sizeof hello))
    return false;
  last_touch_len = 0;
#ifdef PG_PAD
  uint8_t prior[PG_REPORT_SIZE]={};
  int64_t last_pad=0, answered=-1000000;
#else
  unsigned previous=~0u;
#endif
  stats_since=papp_time_us();
  memset(&stat,0,sizeof stat);

  static Reader r;
  r.net = net;
  r.sock = s;
  r.stop = false;
#ifdef PG_ONE
  r.team = 0;
  r.window = 0;
  r.panel = 0;
  r.turned = 0;
  r.fast = 0;
  r.fast_heard = 0;
  r.clock = 0;
  r.received = 0;
#endif
  r.heard = (uint32_t)papp_time_us();
  r.free_q[0] = papp_queue_create(SLOTS, 1);
  r.free_q[1] = papp_queue_create(SOUNDS, 1);
  r.ready_q = papp_queue_create(ITEMS + 1, sizeof(Item));  // + the CLOSED
  for (uint8_t i = 0; i < ITEMS; i++)
    give_back(&r, i);
  papp_thread_cfg_t cfg{};
  cfg.name = "portall_rx";
  cfg.stack_size = 8192;
  cfg.prio = PAPP_PRIO_HIGH;
  cfg.core = -1;
  papp_thread_t *reader = papp_thread_create(reader_main, &r, &cfg);
  if (!reader) {
    papp_queue_destroy(r.free_q[0]);
    papp_queue_destroy(r.free_q[1]);
    papp_queue_destroy(r.ready_q);
    return false;
  }
  outbox_open(net, s);

  bool changed = false, failed = false, closed = false, quit = false;
  bool sized = false;
#ifdef PG_ONE
  PgTimes pending{};
  // window: several pictures in flight, each shown and answered in order.
  // owed: the picture in the buffer is decoded and not answered yet.
  bool window = false, owed = false;
  const uint8_t skipped = 'R';
  // clocked: pictures that have arrived wait in line, and each is shown a
  // constant time after the game drew it.
  bool clocked = false;
  uint32_t rule = 0;
  PgClock rhythm;
  Item line[SLOTS];
  int waiting = 0;
  int64_t show_at = 0;  // the decoded one
  int64_t last_told = 0;
  // Each picture's answer: by TCP until the add-on hears the datagrams, and
  // by UDP from its offer on.
  PgFast fast{};
  bool heard = false;
  uint8_t state[PG_REPORT_SIZE] = {};
  auto tell = [&] {
    fast.received = (uint16_t)__atomic_load_n(&r.received, __ATOMIC_ACQUIRE);
    send_fast(fast, state);
    last_told = papp_time_us();
  };
  auto answer = [&](const uint8_t *data, unsigned len) {
    fast.answer(data, len);
    if (outbox.udp)
      tell();
    return heard || send_all(net, s, data, len);
  };
#endif
  int64_t presented = 0, three_since = 0, four_since = 0;
  bool four_done = false;
  stats_since = papp_time_us();
  while (!failed && !closed && !(quit = papp_exit_requested())) {
    // Everything that has arrived, so the rectangles of one picture are
    // presented together; wait a little when nothing has.
    Item got[ITEMS + 1];
    int n = 0;
#ifdef PG_ONE
    if (clocked) {
      // Sound is played as it comes. Until the decoded picture's time, or until
      // something arrives when there is none.
      const int64_t left = show_at - papp_time_us();
      uint32_t pause = !changed ? (waiting ? 0 : 4) : left < 1000 ? 0 : left < 4000 ? (uint32_t)(left / 1000) : 4;
      Item it;
      while (n + waiting < ITEMS && papp_queue_recv(r.ready_q, &it, pause)) {
        pause = 0;
        if (it.type != TYPE_JPEG) {
          got[n++] = it;
          continue;
        }
        if (it.stamp) {
          const int64_t now = papp_time_us();
          it.drawn = rhythm.arrived(it.stamp, now - (uint32_t)((uint32_t)now - it.times.payload));
        }
        line[waiting++] = it;
      }
      if (outbox.udp && fast.received != (uint16_t)__atomic_load_n(&r.received, __ATOMIC_ACQUIRE))
        tell();  // the add-on sends the next one when this one is no longer on the Wi-Fi
      if (!changed && waiting) {
        // After a silence several come at once: those whose time has passed
        // when the next one's comes too would only hold it back.
        int first = 0;
        const int64_t ready = papp_time_us() + rhythm.spent;
        while (first + 1 < waiting && line[first].stamp && line[first + 1].stamp &&
               rhythm.at(line[first + 1].drawn) <= ready) {
          give_back(&r, line[first++].slot);
          stat.dropped++;
          if (!answer(&skipped, 1))
            failed = true;
        }
        got[n++] = line[first++];
        waiting -= first;
        for (int i = 0; i < waiting; i++)
          line[i] = line[first + i];
      }
    } else
#endif
    if (papp_queue_recv(r.ready_q, &got[0], changed ? 0 : 4))
      for (n = 1; n < ITEMS + 1; n++) {
#ifdef PG_ONE
        // With a window every picture is shown, in its turn: there are never
        // more waiting than the window, and one skipped was sent for nothing.
        if (window && got[n - 1].type == TYPE_JPEG)
          break;
#endif
        if (!papp_queue_recv(r.ready_q, &got[n], 0))
          break;
      }
    // A whole picture makes everything drawn before it pointless: decode
    // only from the newest one. Sound is played whatever comes after it.
    int from = 0;
    for (int i = 0; i < n; i++)
      if (got[i].type == TYPE_JPEG && got[i].x == 0 && got[i].y == 0 &&
          got[i].w == W && got[i].h == H)
        from = i;
#ifdef PG_ONE
    if (!outbox.udp && (fast.offer = __atomic_load_n(&r.fast, __ATOMIC_ACQUIRE)) != 0 &&
        peer.family == PAPP_AF_INET) {
      outbox.to = peer;
      outbox.to.port = (uint16_t)fast.offer;
      outbox.udp = net->socket(PAPP_SOCK_UDP, NULL);
      if (!outbox.udp)
        __atomic_store_n(&r.fast, 0, __ATOMIC_RELEASE);  // by TCP, then
    }
    heard = outbox.udp && __atomic_load_n(&r.fast_heard, __ATOMIC_ACQUIRE);
    if (!window && __atomic_load_n(&r.window, __ATOMIC_ACQUIRE)) {
      const uint8_t yes = 'W';
      if (!send_all(net, s, &yes, 1))
        failed = true;
      window = true;
    }
    if (const uint32_t offer = __atomic_load_n(&r.clock, __ATOMIC_ACQUIRE); offer != rule && window && outbox.udp) {
      const uint8_t yes = 'C';
      if (!rule && !send_all(net, s, &yes, 1))
        failed = true;
      rule = offer;
      clocked = true;
      rhythm.part = (offer & 255) > 1 ? (int)(offer & 255) : 12;
      rhythm.room = (int)(offer >> 8 & 255) * 1000;
    }
    // Panel pictures: offered before any picture, so nothing decoded is lost
    // when the surface becomes the panel.
    if (!panel_mode && !owed && launcher_panels() &&
        __atomic_load_n(quarter() ? &r.turned : &r.panel, __ATOMIC_ACQUIRE)) {
      const uint8_t yes[2] = {'O', (uint8_t)panel_turn()};
      if (!send_all(net, s, yes, sizeof yes))
        failed = true;
      panel_mode = true;
      papp_log(PG_NAME ": panel pictures, turned %d degrees, no copy", panel_turn() * 90);
      // Turned by a quarter, the surface changes with the first upright picture.
      if (!quarter() && W == disp.width && H == disp.height && !make_surface(W, H))
        closed = true;
    }
#endif
    for (int i = 0; i < n; i++) {
      Item &it = got[i];
      if (it.type == CLOSED) {
        closed = true;
        continue;
      }
      // The size comes from the first picture of the session, which the
      // add-on always sends whole. Any later picture at 0,0 may be a mere
      // rectangle of the top left corner, and is never taken for a size.
      bool first = it.type == TYPE_JPEG && !sized;
      if (first)
        sized = true;
      if (first && it.x == 0 && it.y == 0 && (it.w != W || it.h != H) &&
          it.w <= disp.width && it.h <= disp.height && it.w >= 64 &&
          it.h >= 64) {
        papp_log(PG_NAME ": pictures are %ux%u, drawn on a %dx%d panel", it.w,
                 it.h, disp.width, disp.height);
        if (!make_surface(it.w, it.h)) {
          papp_log(PG_NAME ": no surface of that size");
          closed = true;
        }
      }
#ifdef PG_ONE
      if (it.type == TYPE_JPEG && panel_mode && quarter() && it.x == 0 && it.y == 0) {
        // Upright pictures go straight to the panel. One sent before our answer
        // still comes the ordinary way round, on an ordinary surface.
        bool upright = it.w == panel_w() && it.h == panel_h();
        bool ordinary = it.w == disp.width && it.h == disp.height;
        if ((upright != panel_surface) && (upright || ordinary) && !make_surface(it.w, it.h))
          closed = true;
      }
      if (closed) {  // no surface: nothing to draw into
        give_back(&r, it.slot);
        continue;
      }
#endif
      if (it.type == TYPE_JPEG) {
        if (i >= from) {
#ifdef PG_ONE
          if (it.times.active)
            it.times.begin = (uint32_t)papp_time_us();
#endif
          if (draw_jpeg(slot_mem[it.slot], it.len, it.x, it.y, it.w, it.h)) {
#ifdef PG_ONE
            pending = it.times;
            if (pending.active) {
              pending.decoded = (uint32_t)papp_time_us();
              rhythm.decoded((uint32_t)(pending.decoded - pending.begin));
            }
            show_at = it.stamp ? rhythm.at(it.drawn) : 0;
            owed = true;
#endif
            changed = true;
          }
#ifdef PG_ONE
          else if (window && !answer(&skipped, 1))
            failed = true;
#endif
        } else {
          stat.dropped++;
#ifdef PG_ONE
          if (window && !answer(&skipped, 1))
            failed = true;
#endif
        }
      } else
        play(slot_mem[it.slot], it.len, it.w ? it.w : 1, it.h ? it.h : 48000);
      give_back(&r, it.slot);
    }
    int64_t now = papp_time_us();
    stats_tick(now, papp_queue_count(r.ready_q));
    bool due = now - presented >= PRESENT_US;
#ifdef PG_ONE
    // The launcher itself waits for the panel (lock() after a present), so a
    // decoded picture never has to wait here, where a newer one replaced it.
    due = due || window;
    if (clocked && show_at - now >= 1000)
      due = false;
#endif
    if (changed && due) {
      int64_t t = papp_time_us();
      present();
      const int64_t locked = papp_time_us();
      stat.present_us += locked - t;
      stat.presents++;
#ifdef PG_ONE
      uint8_t ack[23];
      unsigned len = pending.encode(ack, (uint32_t)t, (uint32_t)locked, clocked);
      pending.active = false;
      // Without a window every present is answered, as before.
      if ((owed || !window) && !answer(ack,len)) failed=true;
      owed = false;
#else
      const uint8_t ack=82; if(!send_all(net,s,&ack,1)) failed=true;
#endif
      presented = now;
#ifdef PG_PAD
      answered = now;
#endif
      changed = false;
    }
#ifdef PG_PAD
#ifndef PG_ONE
    uint8_t state[PG_REPORT_SIZE];
#endif
    bool team=false;
#ifdef PG_ONE
    team=__atomic_load_n(&r.team,__ATOMIC_ACQUIRE)!=0;
#endif
    const int bytes=pg_report(state,team);
#ifdef PG_ONE
    if (heard && last_told > last_pad && !memcmp(prior, state, bytes))
      last_pad = last_told;  // the datagram of an answer had the pads too
#endif
    if(!outbox_busy() && (now-last_pad>=pad_pause(now-answered) || (now-last_pad>=8000 && memcmp(prior,state,bytes)))){
#ifdef PG_ONE
      if(outbox.udp) tell();
      if(!heard)
#endif
      if(!send_all(net,s,state,bytes)) failed=true;
      memcpy(prior,state,bytes);
      last_pad=now;
    }
#else
    papp_gamepad_t pad{};
    bool plugged=papp_input_gamepad(0,&pad);
    unsigned keys=plugged ? pad.buttons : 0;
    if(papp_input_key_down(80)||pad.lx < -10000) keys|=PAPP_BTN_LEFT;
    if(papp_input_key_down(79)||pad.lx > 10000) keys|=PAPP_BTN_RIGHT;
    if(papp_input_key_down(82)||pad.ly < -10000) keys|=PAPP_BTN_UP;
    if(papp_input_key_down(81)||pad.ly > 10000) keys|=PAPP_BTN_DOWN;
    if(papp_input_key_down(44)||papp_input_key_down(40)) keys|=PAPP_BTN_A;
    if(papp_input_key_down(41)) keys|=PAPP_BTN_B;
    if(papp_input_key_down(28)) keys|=PAPP_BTN_Y;
    if(papp_input_key_down(43)) keys|=PAPP_BTN_SELECT;
    if(papp_input_key_down(58)) keys|=PAPP_BTN_START;
    if(keys!=previous){
      uint8_t m[]={'G',(uint8_t)keys,(uint8_t)(keys>>8),(uint8_t)(keys>>16),(uint8_t)(keys>>24)};
      if(!send_all(net,s,m,sizeof m)) failed=true;
      previous=keys;
    }
#endif
    int fingers = touches(net, s, &failed);
    // Four fingers held a second: the measurements on or off.
    if (fingers >= 4) {
      if (!four_since)
        four_since = now;
      else if (now - four_since >= 1000000 && !four_done) {
        show_stats = !show_stats;
        four_done = true;
        // Overlay updates with the next received frame.
      }
    } else
      four_since = 0, four_done = false;
    if (fingers == 3) {
      if (!three_since)
        three_since = now;
      else if (now - three_since >= EXIT_HOLD_US) {
        quit = true;
        break;
      }
    } else
      three_since = 0;
    // Signed: the reader may note a later time than the one just read here, and
    // unsigned that was an hour of silence, which closed a healthy session.
    const uint32_t clock = (uint32_t)papp_time_us();
    if ((int32_t)(clock - __atomic_load_n(&r.heard, __ATOMIC_RELAXED)) > SILENCE_US) {
      papp_log(PG_NAME ": nothing from the add-on for 30 s, waiting again");
      break;
    }
  }
  __atomic_store_n(&r.stop, true, __ATOMIC_RELEASE);
  // The reader may be waiting to hand over an item: take them until it ends.
  Item it;
  while (!papp_thread_join(reader, 20, NULL))
    while (papp_queue_recv(r.ready_q, &it, 0))
      if (it.type != CLOSED)
        give_back(&r, it.slot);
  papp_queue_destroy(r.free_q[0]);
  papp_queue_destroy(r.free_q[1]);
  papp_queue_destroy(r.ready_q);
  outbox_close();
  if (outbox.udp)
    net->close(outbox.udp);
  outbox.udp = NULL;
  return quit || papp_exit_requested();
}

// The launcher keeps an app's main thread on core 0, where the Wi-Fi's SDIO
// workers run above it: the busier the link, the longer a picture took there.
// A thread bound to no core runs on whichever is free.
struct Session {
  const papp_if_net_t *net;
  papp_sock_t *sock;
  papp_addr_t peer;
  bool quit;
};
static int session_main(void *arg) {
  Session *it = (Session *)arg;
  it->quit = serve(it->net, it->sock, it->peer);
  return 0;
}
static bool run_session(const papp_if_net_t *net, papp_sock_t *s, const papp_addr_t &peer) {
  Session it{net, s, peer, false};
  papp_thread_cfg_t cfg{};
  cfg.name = "portall_ui";
  cfg.stack_size = 16384;  // as the main thread: the HOME menu runs in present()
  cfg.prio = PAPP_PRIO_NORMAL;
  cfg.core = -1;
  papp_thread_t *t = papp_thread_create(session_main, &it, &cfg);
  if (!t) {
    papp_log(PG_NAME ": no memory for the picture thread, on the main one");
    return serve(net, s, peer);
  }
  papp_thread_join(t, PAPP_WAIT_FOREVER, NULL);
  return it.quit;
}

static void free_slots() {
  for (int i = 0; i < ITEMS; i++)
    if (slot_mem[i]) {
      papp_free(slot_mem[i]);
      slot_mem[i] = NULL;
    }
}

int main(int, char **) {
  if (!open_screen()) {
    papp_log(PG_NAME ": no display");
    return -1;
  }
  const papp_if_net_t *net = papp_net();
  codec = papp_codc();
  if (!codec || !codec->jpeg_decode) {
    papp_ui_message(PG_NAME,
                    "This launcher has no hardware JPEG decoder for apps.\n"
                    "Update the P4 Launcher to 0.37 or later.");
    return -1;
  }
  if (!net) {
    papp_ui_message(PG_NAME, "This launcher has no network service.");
    return -1;
  }
  for (int i = 0; i < ITEMS; i++)
    if (!(slot_mem[i] = (uint8_t *)papp_alloc(i < SLOTS ? PAYLOAD_MAX : SOUND_MAX, PAPP_MEM_LARGE, 64))) {
      free_slots();
      return -1;
    }
  fill(0, 0, W, H, BG);
#ifdef PG_ONE
  centred(H / 2, "Wi-Fi ...", false, INK);
#else
  centred(H / 2, "Joining the network...", false, INK);
#endif
  present();
  if (net->up && net->up(20000) != PAPP_E_OK) {
    papp_ui_message(PG_NAME,
                    "No network. Join a Wi-Fi network in Settings first.");
    free_slots();
    return -1;
  }
  papp_sock_t *listener = NULL;
  const unsigned first = PORT;
  for (unsigned port=first; port<=
#ifdef PG_AUTO
       5019
#else
       first
#endif
       ; ++port) {
    listener = net->socket(PAPP_SOCK_TCP, NULL);
    if (!listener) break;
    net->set_opt(listener,PAPP_SO_REUSEADDR,1);
    if (net->bind(listener,port)==PAPP_E_OK && net->listen(listener,1)==PAPP_E_OK) {
#ifdef PG_AUTO
      PORT=port;
#endif
      break;
    }
    net->close(listener);
    listener=NULL;
  }
  if (!listener) {
    papp_ui_message(PG_NAME, "Port is not free on this device.");
    if (listener)
      net->close(listener);
    free_slots();
    return -1;
  }

  const char *status = "Not connected yet";
  bool quit = false;
  while (!quit && !papp_exit_requested()) {
#ifdef PG_AUTO
    auto *udp=net->socket(PAPP_SOCK_UDP,NULL);
    if (udp) net->set_opt(udp,PAPP_SO_BROADCAST,1);
    announce(net,udp);
    int64_t next=papp_time_us()+ANNOUNCE_US;
#endif
    waiting_screen(net, status);
    papp_sock_t *client = NULL;
    papp_addr_t from{};
    while (!client && !papp_exit_requested()) {
#ifdef PG_AUTO
      if (papp_time_us()>=next) {
        announce(net,udp);
        next=papp_time_us()+ANNOUNCE_US;
      }
#endif
      int err = 0;
      client = net->accept(listener, &from, 50, &err);
#ifdef PG_PAD
      if (!client) waiting_screen(net,status);
#endif
      if (!client && button_pressed()) {
        quit = true;
        break;
      }
    }
#ifdef PG_AUTO
    if (udp) net->close(udp);
#endif
    if (!client)
      break;
    papp_log(PG_NAME ": the add-on connected");
    quit = run_session(net, client, from);
    net->close(client);
    if (audio) {
      papp_audio_close(audio);
      audio = NULL;
    }
    status = "Disconnected. Waiting for server.";
    bool was_panel = panel_surface;
    panel_mode = false;     // the next add-on offers again
    if (!quit && (was_panel || W != disp.width || H != disp.height) &&
        !make_surface(disp.width, disp.height))
      break;
  }
  net->close(listener);
  free_slots();
  papp_disp_surface_destroy(surface);
  return 0;
}
