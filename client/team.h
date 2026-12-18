// SPDX-License-Identifier: MIT
// An old PG2 server sees the original J frame. A new one opts in using a
// zero-length heartbeat, before the first full JPEG. ESP32-P4 is little endian.
#pragma once
#include <stdint.h>
#include <string.h>

static constexpr int PG_REPORT_SIZE = 82;
static inline bool pg_team_request(const uint8_t *h) {
  const uint8_t request[16]={0,0,255,0xe4,'P','G','4',1};
  return memcmp(h, request, sizeof request)==0;
}

static inline void pg_input_bytes(uint8_t *to, const papp_gamepad_t &p) {
  const int16_t axes[]={p.lx,p.ly,p.rx,p.ry};
  const uint16_t triggers[]={p.lt,p.rt};
  memcpy(to,&p.buttons,4);
  memcpy(to+4,axes,8);
  memcpy(to+12,triggers,4);
}

static inline int pg_report(uint8_t *out, bool team) {
  memset(out,0,PG_REPORT_SIZE);
  out[0]=team?'K':'J';
  int best=0;
  for (int i=0; i<4 && i<PAPP_MAX_PLAYERS; ++i) {
    papp_gamepad_t p{};
    if (!papp_input_gamepad(i,&p)) continue;
    if (team) {
      out[1]|=(1u<<i);
      uint8_t *dest=out+2+20*i;
      memcpy(dest,&p.vid,2);
      memcpy(dest+2,&p.pid,2);
      pg_input_bytes(dest+4,p);
    } else {
      int score=(p.vid || p.pid)?2:1;
      if (score>best) {
        pg_input_bytes(out+1,p);
        best=score;
      }
    }
  }
  return team?PG_REPORT_SIZE:17;
}
