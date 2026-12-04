#include "simulator/nav_pvt.h"
#include <cassert>
#include <cstdio>

int main() {
  uint8_t frame[100] = {0xb5,0x62,1,7,92,0};
  uint8_t *p = frame + 6;
  p[4] = 0xea; p[5] = 7; p[6] = 12; p[7] = 3; p[11] = 7;
  p[20] = 3; p[21] = 1; p[23] = 8;
  p[40] = 0xd2; p[41] = 4; p[76] = 135;
  for (unsigned j = 0; j < 4; ++j) {
    p[24+j] = uint32_t(-452500000) >> (8*j);
    p[28+j] = uint32_t(125000000) >> (8*j);
  }
  NavPvt nav;
  auto send = [&](uint32_t now, bool corrupt) {
    uint8_t a = 0, b = 0;
    for (unsigned i = 2; i < 98; ++i) { a += frame[i]; b += a; }
    frame[98] = a; frame[99] = corrupt ? b ^ 1 : b;
    for (auto byte : frame) nav.feed(byte, now);
  };
  nav.feed('$', 0); nav.feed(0xb5, 0);
  send(100, true);
  assert(!nav.samples);
  send(100, false);
  assert(nav.samples == 1 && nav.year == 2026 && nav.satellites == 8);
  assert(nav.positionValid && nav.timeValid && nav.longitude == -452500000 && nav.latitude == 125000000);
  assert(nav.fixType == 3 && nav.horizontalAccuracyMm == 1234 && nav.pDop100 == 135);
  p[78] = 1; send(110, false); assert(!nav.positionValid); p[78] = 0;
  assert(nav.fresh(2609) && !nav.fresh(2610));
  p[20] = 0; p[11] = 3;
  send(3000, false);
  assert(!nav.positionValid && !nav.timeValid && nav.samples == 3);
  puts("PASS NAV-PVT checksum, fix loss, signed coordinates, UTC validity and expiry");
}
