// Software-only accessory models. All positions, temperatures and loads are synthetic.
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <math.h>

class OpticalAccessories {
  double position = 30000, target = 30000, jog = 0;
  double calibrationTime = 0;
  bool calibrated = true;
  uint8_t mode[2] = {1, 1}, duty[2] = {0, 0}, aggression[2] = {5, 5};

  static void pack(uint8_t *out, unsigned bytes, uint32_t value) {
    while (bytes) { out[--bytes] = value & 255; value >>= 8; }
  }

public:
  void stop() { target = position; jog = 0; calibrationTime = 0; }
  void tick(double dt) {
    if (calibrationTime > 0) {
      calibrationTime -= dt;
      if (calibrationTime <= 0) { calibrated = true; calibrationTime = 0; }
    }
    if (jog) {
      position = fmax(0, fmin(60000, position + jog * dt));
      target = position;
      if (position == 0 || position == 60000) jog = 0;
    } else {
      double step = 2500 * dt;
      position += fmax(-step, fmin(step, target - position));
    }
  }
  // Return payload length, including zero for a successful write, or -1 for unsupported.
  int answer(uint8_t dest, uint8_t cmd, const uint8_t *d, size_t n, uint8_t *out) {
    if (dest == 0x12) {
      if (cmd == 0x05 && !n) { pack(out, 2, 0x1ba8); return 2; }
      if (cmd == 0xfe && !n) { pack(out, 4, 0x01000001); return 4; }
      if (cmd == 0x01 && !n) { pack(out, 3, (uint32_t)position); return 3; }
      if (cmd == 0x13 && !n) { out[0] = position == target && !jog && !calibrationTime ? 255 : 0; return 1; }
      if (cmd == 0x2c && !n) { pack(out, 4, 0); pack(out + 4, 4, calibrated ? 60000 : 0); return 8; }
      if (cmd == 0x2b && !n) { out[0] = calibrated; out[1] = calibrationTime ? 1 : 0; return 2; }
      if (cmd == 0x2a && n == 1 && d[0] <= 1) {
        stop();
        if (d[0]) { calibrationTime = 2; calibrated = false; }
        return 0;
      }
      if ((cmd == 0x24 || cmd == 0x25) && n == 1 && d[0] <= 9) {
        stop(); jog = (cmd == 0x24 ? 1 : -1) * 200 * d[0]; return 0;
      }
      if ((cmd == 0x02 || cmd == 0x17) && n == 3 && calibrated) {
        uint32_t next = (uint32_t(d[0]) << 16) | (uint32_t(d[1]) << 8) | d[2];
        if (next > 60000) return -1;
        jog = 0; target = next; return 0;
      }
      return -1;
    }
    if (dest != 0xbb && dest != 0x17) return -1;
    if (cmd == 0xfe && !n) { pack(out, 4, 0x01000002); return 4; }
    if (dest == 0xbb) {
      if (cmd == 0x05 && !n) { pack(out, 2, 0x0107); return 2; }
      return -1;
    }
    if (cmd == 0x10 && !n) { out[0] = 3; return 1; }
    if (cmd == 0x11 && n == 1 && d[0] < 2) { out[0] = d[0] + 1; return 1; }
    if (cmd == 0x11 && n == 1 && d[0] == 2) {
      out[0] = 0x11; out[1] = 1; pack(out+2, 2, 0); out[4] = 0; pack(out+5, 2, 12000); return 7;
    }
    if (cmd == 0x18 && !n) { pack(out, 4, 20000); pack(out+4, 4, 9260); out[8] = 50; return 9; }
    if (cmd == 0x00 && !n) {
      pack(out, 2, 12000); pack(out+2, 2, (duty[0]+duty[1])*1000/255);
      pack(out+4, 2, 0); return 6;
    }
    if (cmd == 0x04 && !n) { pack(out, 2, 4000); pack(out+2, 2, 10000); return 4; }
    if (!n || d[0] > 1) return -1;
    uint8_t channel = d[0];
    if (cmd == 0x12 && n == 1) {
      out[0] = channel+1; out[1] = mode[channel]; out[2] = duty[channel];
      out[3] = out[4] = 0; out[5] = aggression[channel]; pack(out+6, 4, 20000); return 10;
    }
    if (cmd == 0x16 && n == 3 && (d[1] == 1 || d[1] == 2) && d[2] >= 1 && d[2] <= 10) {
      mode[channel] = d[1]; aggression[channel] = d[2]; duty[channel] = 0; return 0;
    }
    if (cmd == 0x17 && n == 2) { mode[channel] = 0; duty[channel] = d[1]; return 0; }
    return -1;
  }
};
