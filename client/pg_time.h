// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>

// PG2 unmarked JPEG -> one 'R' as before. Full JPEG with cmd 0xd1 -> 'M',
// frame id (u16 LE) and five consecutive durations in microseconds (u32 LE).
// One frame in flight. Unsigned subtraction tolerates the 32-bit clock wrap.
struct PgTimes {
  bool active;
  uint16_t id;
  uint32_t header, payload, begin, decoded;

  unsigned encode(uint8_t (&buf)[23], uint32_t submit, uint32_t locked) const {
    if (!active) {
      buf[0] = 'R';
      return 1;
    }
    buf[0] = 'M';
    buf[1] = (uint8_t)id;
    buf[2] = (uint8_t)(id >> 8);
    const uint32_t us[] = {payload-header, begin-payload, decoded-begin,
                           submit-decoded, locked-submit};
    for (unsigned i=0; i<5; ++i)
      for (unsigned b=0; b<4; ++b)
        buf[3+4*i+b] = (uint8_t)(us[i] >> (8*b));
    return sizeof buf;
  }
};
