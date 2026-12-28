// SPDX-License-Identifier: MIT
// Answers by UDP (PortallRetro 1.1.5). By TCP an answer lost on the Wi-Fi holds
// back all that follow it, and lwIP sends lost packets again one at a time or
// after a second: 0.1 s of bad reception froze the picture for half a second,
// 0.4 s for several. Here every datagram repeats the last four answers, how
// many there were since the session began, and the pads: the next one to get
// through says it all. The add-on offers its port and a token; the app answers
// both ways until the add-on says that the datagrams get through.
#pragma once
#include <stdint.h>
#include <string.h>

static constexpr unsigned PG_SLOT = 23, PG_KEPT = 4;
static constexpr unsigned PG_FAST_SIZE = 16 + PG_KEPT * PG_SLOT + PG_REPORT_SIZE;

// The add-on's port (low half) and token, or 0.
static inline uint32_t pg_fast_offer(const uint8_t *h) {
  const uint8_t offer[8]={0,0,255,0xe4,'P','G','8',5};
  if (memcmp(h,offer,8)) return 0;
  return h[8]|h[9]<<8|(uint32_t)h[10]<<16|(uint32_t)h[11]<<24;
}
static inline bool pg_fast_heard(const uint8_t *h) {
  const uint8_t heard[16]={0,0,255,0xe4,'P','G','9',6};
  return memcmp(h,heard,16)==0;
}

struct PgFast {
  uint32_t offer, number, count;
  uint16_t received;  // pictures that have arrived whole since the session began (pg_clock.h)
  uint8_t slots[PG_KEPT][PG_SLOT];

  void answer(const uint8_t *data, unsigned len) {
    uint8_t *slot=slots[count++%PG_KEPT];
    memset(slot,0,PG_SLOT);
    memcpy(slot,data,len);
  }
  // PGU1, token, received, number, count (little endian), the answers, the pads.
  void encode(uint8_t *to, const uint8_t *report) {
    const uint8_t head[8]={'P','G','U','1',(uint8_t)(offer>>16),(uint8_t)(offer>>24),
                             (uint8_t)received,(uint8_t)(received>>8)};
    ++number;
    memcpy(to,head,8);
    memcpy(to+8,&number,4);
    memcpy(to+12,&count,4);
    memcpy(to+16,slots,sizeof slots);
    memcpy(to+16+sizeof slots,report,PG_REPORT_SIZE);
  }
};
