// UBX NAV-PVT stream decoder. Ignore NMEA and only publish complete, checksum-valid samples.
#pragma once
#include <stdint.h>

struct NavPvt {
  uint16_t year = 0;
  uint8_t month = 0, day = 0, hour = 0, minute = 0, second = 0, satellites = 0;
  bool positionValid = false, timeValid = false;
  int32_t latitude = 0, longitude = 0; // degrees times 10^7
  uint32_t horizontalAccuracyMm = 0;
  uint16_t pDop100 = 0;
  uint8_t fixType = 0;
  uint32_t samples = 0, lastMs = 0;
  bool fresh(uint32_t now) const { return samples && now - lastMs < 2500; }

  void feed(uint8_t b, uint32_t now) {
    if (offset == 0) { if (b == 0xb5) offset = 1; return; }
    if (offset == 1) {
      offset = b == 0x62 ? 2 : (b == 0xb5 ? 1 : 0);
      a = c = 0;
      return;
    }
    if (offset < 6) {
      header[offset - 2] = b;
      sum(b);
      if (++offset == 6) {
        length = header[2] | (uint16_t(header[3]) << 8);
        if (length > 4096) offset = 0;
      }
      return;
    }
    if (offset < 6 + length) {
      if (offset < 6u + sizeof(payload)) payload[offset - 6] = b;
      sum(b);
      ++offset;
    } else if (offset == 6 + length) {
      checkA = b;
      ++offset;
    } else {
      if (checkA == a && b == c && header[0] == 1 && header[1] == 7 && length == 92) {
        year = payload[4] | (uint16_t(payload[5]) << 8);
        month = payload[6]; day = payload[7]; hour = payload[8];
        minute = payload[9]; second = payload[10]; satellites = payload[23];
        timeValid = (payload[11] & 7) == 7;
        longitude = coord(24); latitude = coord(28);
        fixType = payload[20];
        horizontalAccuracyMm = static_cast<uint32_t>(coord(40));
        pDop100 = payload[76] | (uint16_t(payload[77]) << 8);
        positionValid = (payload[21] & 1) && !(payload[78] & 1) && fixType >= 2 && fixType <= 4
          && latitude >= -900000000 && latitude <= 900000000
          && longitude >= -1800000000 && longitude <= 1800000000;
        lastMs = now;
        ++samples;
      }
      offset = 0;
    }
  }
private:
  uint16_t offset = 0, length = 0;
  uint8_t header[4] = {}, payload[79] = {}, a = 0, c = 0, checkA = 0;
  void sum(uint8_t b) { a += b; c += a; }
  int32_t coord(unsigned i) const {
    uint32_t v = 0;
    for (unsigned j = 0; j < 4; ++j) v |= uint32_t(payload[i+j]) << (8*j);
    return static_cast<int32_t>(v);
  }
};
