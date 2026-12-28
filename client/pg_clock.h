// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>

// When a picture goes to the panel (PortallRetro 1.1.6). Shown as they come, pictures follow the Wi-Fi's moods: one
// waits 40 ms, the next one 10, and the movement goes by jerks. The add-on says when the game drew each of them; shown
// a constant time after that, they move as in the game.
//
// That time is what nearly all the pictures of the last second needed to be ready, and not much more than the usual one:
// a long silence of the radio is not worth keeping every later picture back.
struct PgClock {
  static constexpr int KEPT = 48;          // pictures the rule looks back at
  static constexpr int64_t AWAY = 250000;  // microseconds: further off than this, start again
  // Set by the add-on: one picture in `part` may come too late, and none waits `room` microseconds more than the usual.
  int part = 12, room = 20000;

  int count = 0;
  uint16_t last = 0;
  int64_t drawn = 0;    // the game's time
  int64_t wait = 0;     // from there to the panel, on our own clock
  int64_t heard = 0;    // when the last picture arrived
  int64_t spent = 10000;  // one decode
  int64_t took[KEPT];

  // A picture has arrived whole at `now`. stamp: when the game drew it, in quarters of a millisecond on 16 bits.
  // Returns the same in the game's own time, for at().
  int64_t arrived(uint16_t stamp, int64_t now) {
    if (count)
      drawn += (int64_t)(uint16_t)(stamp - last) * 250;
    const int64_t mine = now + spent - drawn, off = mine - wait;
    if (!count || now - heard > 2 * AWAY || off > AWAY || off < -AWAY) {  // the first one, or after a pause
      count = 0;
      wait = mine;
    }
    last = stamp;
    heard = now;
    took[count++ % KEPT] = mine;
    const int n = count < KEPT ? count : KEPT;
    int64_t order[KEPT];
    for (int i = 0; i < n; i++) {
      int j = i;
      for (; j && order[j - 1] > took[i]; j--)
        order[j] = order[j - 1];
      order[j] = took[i];
    }
    if (count >= 2 * KEPT)
      count -= KEPT;  // only its remainder and "a full second" matter
    int64_t want = order[n - 1 - n / part];
    if (want > order[n / 2] + room)
      want = order[n / 2] + room;
    // Up at once, down slowly: 1.5 ms a picture cannot be seen in the movement.
    const int64_t gap = want - wait;
    wait += gap > 1500 ? 1500 : gap < -250 ? -250 : gap;
    return drawn;
  }
  void decoded(int64_t micros) { spent += (micros - spent) / 8; }
  int64_t at(int64_t when) const { return when + wait; }
};

// The add-on's offer, followed by the rule: part, room in milliseconds. The app answers 'C' to the first one; from then
// on JPEG pictures may carry their stamp in bytes 0-1 of the header, the datagrams say how many pictures have arrived,
// and the last duration of each answer carries in its upper half when the picture was shown (quarters of a millisecond).
static inline uint32_t pg_clock_offer(const uint8_t *h) {
  const uint8_t offer[8] = {0, 0, 255, 0xe4, 'P', 'G', 'A', 7};
  for (unsigned i = 0; i < sizeof offer; ++i)
    if (h[i] != offer[i]) return 0;
  return 1u << 16 | h[8] | (uint32_t)h[9] << 8;
}
