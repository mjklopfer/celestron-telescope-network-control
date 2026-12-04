#pragma once
#include <Arduino.h>
#include <Wire.h>
#include "setup_snapshot.h"

class BoardEeprom {
  static constexpr uint8_t address = 0x57;
  void select(unsigned offset) {
    Wire.beginTransmission(address);
    Wire.write(uint8_t(offset >> 8));
    Wire.write(uint8_t(offset));
  }
public:
  bool read(unsigned offset, uint8_t *out, size_t n) {
    while (n) {
      const size_t chunk = n > 16 ? 16 : n;
      select(offset);
      if (Wire.endTransmission(false) || Wire.requestFrom(address, chunk) != chunk) return false;
      for (size_t i = 0; i < chunk; ++i) *out++ = Wire.read();
      offset += chunk; n -= chunk;
    }
    return true;
  }
  bool write(unsigned offset, const uint8_t *data, size_t n) {
    while (n) {
      size_t chunk = 16 - offset % 16; // bounded Wire writes; never cross a 32-byte EEPROM page
      if (chunk > n) chunk = n;
      select(offset);
      if (Wire.write(data, chunk) != chunk || Wire.endTransmission()) return false;
      uint32_t started = millis();
      for (;;) {
        Wire.beginTransmission(address);
        if (!Wire.endTransmission()) break;
        if (millis() - started >= 12) return false;
        delay(1);
      }
      data += chunk; offset += chunk; n -= chunk;
    }
    return true;
  }
};

inline String utcNumber(uint32_t utc) { return utc ? String(utc) : String("null"); }

inline String fixJson(const FixSample &f) {
  if (!f.present) return "null";
  String s = "{\"fix_utc\":" + utcNumber(f.utc) + ",\"fix_type\":" + String(f.fixType);
  s += ",\"position_valid\":"; s += f.positionValid ? "true" : "false";
  s += ",\"satellites_used\":" + String(f.satellites);
  s += ",\"horizontal_accuracy_mm\":" + String(f.hAccMm) + ",\"pdop_x100\":" + String(f.pDop100);
  s += ",\"latitude_deg\":" + (f.positionValid ? String(f.latE7 * 1e-7, 7) : String("null"));
  s += ",\"longitude_deg\":" + (f.positionValid ? String(f.lonE7 * 1e-7, 7) : String("null"));
  return s + "}";
}

inline String snapshotJson(const SetupSnapshot &r, uint32_t now, uint32_t maxAge) {
  String s;
  s.reserve(1000);
  s = "{\"status\":\"ok\",\"schema\":1,\"timezone\":\"UTC\",\"generation\":" + String(r.generation);
  s += ",\"rtc_utc\":" + utcNumber(now) + ",\"saved_utc\":" + utcNumber(r.savedUtc);
  s += ",\"hand_controller_time\":";
  if (r.hcZoneKnown) {
    int hours = r.hcZoneByte < 128 ? int(r.hcZoneByte) : int(r.hcZoneByte)-256;
    s += "{\"standard_offset_hours\":" + String(hours) + ",\"zone_byte\":" + String(r.hcZoneByte)
       + ",\"dst_byte\":" + String(r.hcDstByte) + "}";
  } else s += "null";
  s += ",\"observation\":" + fixJson(r.observation) + ",\"last_good_fix\":" + fixJson(r.lastGood);
  s += ",\"max_age_s\":" + String(maxAge) + ",\"site_state\":\"" + siteState(r.lastGood, now, maxAge) + "\"";
  s += ",\"fix_age_s\":"; s += r.lastGood.good() && now >= r.lastGood.utc ? String(now-r.lastGood.utc) : String("null");
  s += ",\"mount\":{\"source\":\"sham\",\"captured_utc\":" + utcNumber(r.mountUtc);
  s += ",\"az_backlash_positive\":" + String(r.mount.backlash[0][0]) + ",\"az_backlash_negative\":" + String(r.mount.backlash[0][1]);
  s += ",\"el_backlash_positive\":" + String(r.mount.backlash[1][0]) + ",\"el_backlash_negative\":" + String(r.mount.backlash[1][1]);
  s += ",\"az_approach\":" + String(r.mount.approach[0]) + ",\"el_approach\":" + String(r.mount.approach[1]);
  s += ",\"az_cordwrap_enabled\":"; s += r.mount.cordwrap ? "true" : "false";
  s += ",\"az_cordwrap_position_counts\":" + String(r.mount.cordwrapPosition) + "}}";
  return s;
}
