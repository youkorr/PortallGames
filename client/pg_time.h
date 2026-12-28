// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>

// PG2 unmarked JPEG -> one 'R' as before. Full JPEG with cmd 0xd1 -> 'M',
// frame id (u16 LE) and five consecutive durations in microseconds (u32 LE).
// One frame in flight, or up to three once the add-on offers a window
// (pg_window_offer) and the app answers 'W': then every JPEG gets exactly one
// answer, in order, 'R' for one that failed (before 1.0.3: or was skipped).
// Unsigned subtraction tolerates the 32-bit clock wrap.
static inline bool pg_window_offer(const uint8_t *h) {
  const uint8_t offer[16]={0,0,255,0xe4,'P','G','5',2};
  for (unsigned i=0; i<sizeof offer; ++i)
    if (h[i]!=offer[i]) return false;
  return true;
}

// Panel pictures (PortallRetro 1.0.2): the add-on sends pictures of the
// panel's size turned for the panel and in JPEG 4:2:2 once the app answers
// 'O' and the panel's quarter turns. The app then decodes them straight into
// the launcher's framebuffers (DISP v6 panel surfaces), with no PPA copy.
static inline bool pg_panel_offer(const uint8_t *h) {
  const uint8_t offer[16]={0,0,255,0xe4,'P','G','6',3};
  for (unsigned i=0; i<sizeof offer; ++i)
    if (h[i]!=offer[i]) return false;
  return true;
}

// The same for a panel turned by a quarter (PortallRetro 1.1.1): the answer is
// 'O' and 1 or 3, and the pictures come upright, height x width. An offer of
// its own, because an older add-on ends the session on such an answer.
static inline bool pg_turned_offer(const uint8_t *h) {
  const uint8_t offer[16]={0,0,255,0xe4,'P','G','7',4};
  for (unsigned i=0; i<sizeof offer; ++i)
    if (h[i]!=offer[i]) return false;
  return true;
}

struct PgTimes {
  bool active;
  uint16_t id;
  uint32_t header, payload, begin, decoded;

  // clocked: the last duration also says when (pg_clock.h).
  unsigned encode(uint8_t (&buf)[23], uint32_t submit, uint32_t locked, bool clocked = false) const {
    if (!active) {
      buf[0] = 'R';
      return 1;
    }
    buf[0] = 'M';
    buf[1] = (uint8_t)id;
    buf[2] = (uint8_t)(id >> 8);
    uint32_t us[] = {payload-header, begin-payload, decoded-begin,
                     submit-decoded, locked-submit};
    if (clocked)
      us[4] = (us[4] < 65535 ? us[4] : 65535) | submit / 250 << 16;
    for (unsigned i=0; i<5; ++i)
      for (unsigned b=0; b<4; ++b)
        buf[3+4*i+b] = (uint8_t)(us[i] >> (8*b));
    return sizeof buf;
  }
};
