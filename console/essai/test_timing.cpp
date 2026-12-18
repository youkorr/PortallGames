#include "../../client/pg_time.h"
#include <cassert>
#include <cstdio>

int main() {
  uint8_t bytes[23] = {};
  PgTimes t{};
  assert(t.encode(bytes, 4200, 4300) == 1 && bytes[0] == 'R');
  t = {true, 1023, 0xfffffff0u, 24, 50, 1050};
  assert(t.encode(bytes, 4200, 4300) == 23);
  return fwrite(bytes,1,23,stdout) != 23;
}
