// The rule of client/pg_clock.h on made-up Wi-Fis: g++ -I client client/pc/clock.cpp && ./a.out
#include <initializer_list>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "pg_clock.h"
static int bad;
#define EXPECT(ok, ...) do { if (!(ok)) { bad++; printf("ÉCHEC ligne %d : ", __LINE__); printf(__VA_ARGS__); puts(""); } } while (0)
static double any() { return rand() / (RAND_MAX + 1.0); }

struct Seen { double late, moved, wait; };  // share shown late, most the wait moved between two pictures, last wait (ms)
// A game of 60 pictures a second; delay(n): how long the n-th took to arrive, in microseconds.
template <class F> static Seen play(PgClock &c, int64_t &game, int pictures, F delay) {
  int late = 0; double moved = 0, before = 0;
  for (int n = 0; n < pictures; n++, game += 16639) {
    const int64_t arrived = game + (int64_t)delay(n), when = c.arrived((uint16_t)(game / 250), arrived);
    c.decoded(10000);
    const double wait = (c.at(when) - game) / 1000.0;
    if (n > 60) {
      late += c.at(when) < arrived + 10000 - 1500;
      moved = fmax(moved, fabs(wait - before)); }
    before = wait; }
  return {late / double(pictures - 60), moved, before}; }

int main() {
  int64_t game = 1000000;
  { PgClock c; Seen s = play(c, game, 600, [](int) { return 20000; });
    EXPECT(s.late == 0 && s.moved < .6 && fabs(s.wait - 30) < 1, "Wi-Fi régulier : %.2f %.2f ms %.1f ms", s.late, s.moved, s.wait); }
  { PgClock c; srand(1); Seen s = play(c, game, 6000, [](int) { return 20000 + 15000 * any(); });
    EXPECT(s.late < .15 && s.moved < 2.1 && s.wait > 40 && s.wait < 46, "Wi-Fi inégal : %.2f en retard, bouge de %.2f ms, attend %.1f ms", s.late, s.moved, s.wait); }
  { // one long silence now and then does not keep every later picture back
    PgClock c; Seen s = play(c, game, 1200, [](int n) { return fmax(20000, 80000 - n % 60 * 16639); });
    EXPECT(s.wait < 36, "un long silence par seconde : attend %.1f ms", s.wait); }
  { // from bad to good, the wait comes down by itself
    PgClock c; srand(2); play(c, game, 600, [](int) { return 40000 + 20000 * any(); }); Seen s = play(c, game, 600, [](int) { return 20000; });
    EXPECT(fabs(s.wait - 30) < 1, "Wi-Fi redevenu bon : attend %.1f ms", s.wait); }
  { // a pause longer than the stamp can say, and a jump of the clock
    PgClock c; play(c, game, 200, [](int) { return 20000; });
    for (int64_t gone : std::initializer_list<int64_t>{600000, 5000000, 16384000, 16500000, 40000000, 4000000000}) { game += gone;
      Seen s = play(c, game, 100, [](int) { return 20000; });
      EXPECT(s.late == 0 && fabs(s.wait - 30) < 1, "après %.1f s de pause : %.2f en retard, attend %.1f ms", gone / 1e6, s.late, s.wait); } }
  { // the add-on's rule: fewer late ones wait longer
    double before = 0;
    for (int part : {4, 12, 48}) { PgClock c; c.part = part; c.room = 50000; srand(3); Seen s = play(c, game, 3000, [](int) { double x = any(); return 20000 + 30000 * x * x * x; });
      EXPECT(s.wait > before, "une sur %d : attend %.1f ms", part, s.wait); before = s.wait; }
    PgClock c; c.room = 0; srand(3); Seen s = play(c, game, 3000, [](int) { return 20000 + 15000 * any(); });
    EXPECT(s.wait < 40, "sans marge : attend %.1f ms", s.wait); }
  const uint8_t offer[16] = {0, 0, 255, 0xe4, 'P', 'G', 'A', 7, 12, 20}, other[16] = {0, 0, 255, 0xe4, 'P', 'G', '9', 6};
  EXPECT(pg_clock_offer(offer) == (1u << 16 | 20 << 8 | 12) && !pg_clock_offer(other), "l'offre");
  puts(bad ? "horloge : ÉCHEC" : "horloge OK"); return bad != 0; }
