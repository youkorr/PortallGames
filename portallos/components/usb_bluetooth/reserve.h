// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// PortallOS' own: how much sound waits before the speaker gets it, and the edges of what is missing. Plain C++.
#pragma once
#include <stdint.h>
#include <string.h>
#include <algorithm>
#include <atomic>

namespace esphome {
namespace usb_bluetooth {

/* The speaker is a clock: it takes 44 100 frames a second whatever the Wi-Fi
 * does, and a dongle's radio beside the board's antenna keeps the Wi-Fi silent
 * for up to 136 ms (measured on 27 December 2026). A fixed reserve is too
 * short for one room or too long for the others, so this one learns: a tenth
 * of a second at first, then as much more as each break lasted, until the
 * power goes off.
 *
 * What is late is kept and played: the sound falls behind the picture by the
 * length of the break, once, and the next silence of the same length is not
 * heard. After a break it waits for a little sound before it goes on, or each
 * packet that trickles in would be a break of its own.
 *
 * One task takes, any task may ask for aim() and breaks(). */
class Reserve {
 public:
  static constexpr uint32_t FRAME = 4, MS_10 = 441 * FRAME;  // 44.1 kHz stereo
  static constexpr uint32_t FIRST = 10 * MS_10, MOST = 25 * MS_10;
  static constexpr uint32_t AGAIN = 6 * MS_10;   // in hand after a break before it plays again
  static constexpr uint32_t SLACK = 15 * MS_10;  // above the aim before sound is thrown away: what a silence held back
  static constexpr uint32_t PAUSE = 50 * MS_10;  // nothing for that long: not the Wi-Fi, the game has stopped
  static constexpr uint32_t RING = 50 * MS_10;   // to be held for all this

  struct Part {
    uint32_t skip, play;
  };
  /* The speaker wants `len` bytes and `used` are waiting: skip so many, play
   * so many after them; the rest of `len` is silence. */
  Part take(uint32_t used, uint32_t len) {
    uint32_t aim = this->aim_;
    bool full = used > aim + SLACK;
    if (this->state_ != State::PLAYS) {
      const bool broke = this->state_ == State::BROKE;
      if (used < (broke ? AGAIN : aim)) {
        // Alone for that long, it belongs to a sound that is over.
        this->silent_ = used == this->last_ || broke ? this->silent_ + len : 0;
        this->last_ = used;
        if (this->silent_ < PAUSE)
          return {0, 0};
        if (broke)
          this->aim_ = std::max(FIRST, aim - 2 * MS_10);  // the room may have changed: a little less next time
        this->state_ = State::STOPPED;
        this->silent_ = 0;
        this->last_ = 0;
        return {used / FRAME * FRAME, 0};
      }
      if (broke) {
        aim = std::min(MOST, aim + this->silent_);
        this->aim_ = aim;
        this->breaks_ = this->breaks_ + 1;
        full = used > aim + SLACK;
      } else {
        full = true;                                   // what came before the stream was up is old
      }
      this->state_ = State::PLAYS;
    }
    // Too much of it: one jump down to the aim rather than a hundred small ones.
    const uint32_t skip = full && used > aim ? (used - aim) / FRAME * FRAME : 0;
    used -= skip;
    if (used >= len)
      return {skip, len};
    this->state_ = State::BROKE;
    used = used / FRAME * FRAME;
    this->silent_ = len - used;
    return {skip, used};
  }

  uint32_t aim() const { return this->aim_; }
  uint32_t breaks() const { return this->breaks_; }

 private:
  enum class State : uint8_t { STOPPED, PLAYS, BROKE };
  State state_{State::STOPPED};
  uint32_t silent_{0}, last_{0};
  std::atomic<uint32_t> aim_{FIRST}, breaks_{0};
};

/* Where the sound stops dead, or starts again, or jumps, its last sample and
 * the next one have nothing to do with each other. Such a step is a click, and
 * the ear minds it more than the hole. So 3 ms lead from one to the other. */
class Seam {
 public:
  static constexpr uint32_t FRAMES = 128;
  /* `buf` holds `sound` stereo frames; the rest, up to `all`, becomes silence.
   * jumped: some sound was skipped just before. */
  void close(int16_t *buf, uint32_t sound, uint32_t all, bool jumped) {
    if (sound != 0) {
      if (jumped || this->hole_)
        this->start_();
      this->hole_ = false;
      this->lead_(buf, sound);
    }
    if (sound < all) {
      if (!this->hole_)
        this->start_();
      this->hole_ = true;
      memset(buf + 2 * sound, 0, (all - sound) * 4);
      this->lead_(buf + 2 * sound, all - sound);
    }
  }

 private:
  void start_() {
    this->from_[0] = this->last_[0];
    this->from_[1] = this->last_[1];
    this->at_ = 0;
  }
  void lead_(int16_t *buf, uint32_t frames) {
    for (uint32_t i = 0; i < frames && this->at_ < FRAMES; i++, this->at_++)
      for (int c = 0; c < 2; c++)
        buf[2 * i + c] = (int16_t) (this->from_[c] + (buf[2 * i + c] - this->from_[c]) * (int) this->at_ / (int) FRAMES);
    this->last_[0] = buf[2 * frames - 2];
    this->last_[1] = buf[2 * frames - 1];
  }
  int last_[2]{}, from_[2]{};
  uint32_t at_{FRAMES};
  bool hole_{true};
};

}  // namespace usb_bluetooth
}  // namespace esphome
