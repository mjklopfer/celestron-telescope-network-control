#pragma once
#include <Arduino.h>
#include <Wire.h>
#include <RtcDS3231.h>
#include "nav_pvt.h"
#include "bench_pointing.h"

class BenchAccessories {
public:
  void begin() {
    Serial2.setRxBufferSize(4096);
    Serial2.begin(115200, SERIAL_8N1, 16, 17);
    Wire.begin(21, 22, 100000);
    Wire.setTimeOut(30);
    pointing.begin();
  }

  void service(uint32_t now, const ShamSettings &settings) {
    pointing.service(now);
    for (unsigned n = 0; n < 1024 && Serial2.available(); ++n) nav.feed(Serial2.read(), now);
    // Poll read-only when NAV-PVT is not streamed. Never change receiver configuration.
    if (!nav.fresh(now) && now - lastPoll >= 1000) {
      const uint8_t request[] = {0xb5,0x62,0x01,0x07,0,0,0x08,0x19};
      Serial2.write(request, sizeof(request));
      lastPoll = now;
    }
    if (staged && now - lastPart >= 10000) clearTransaction();
    if (memcmp(&lastSettings, &settings, sizeof settings)) {
      lastSettings = settings;
      settingsDirty = true;
      saveSettingsAt = now + 5000;
    }
    if (settingsDirty && int32_t(now - saveSettingsAt) >= 0) {
      String result = saveSnapshot(settings, false);
      settingsDirty = result != "ok";
      saveSettingsAt = now + 30000;
      if (settingsDirty) Serial.println("SNAPSHOT " + result);
    } else if (now - lastAutoCheck >= 30000) {
      lastAutoCheck = now;
      if (observation().good()) {
        String result = saveSnapshot(settings, true);
        if (result != "ok" && result != "unchanged") Serial.println("SNAPSHOT " + result);
      }
    }
  }

  String snapshotCommand(const String &line, const AuxSimulator &mount) {
    uint32_t maxAge = 86400;
    if (line == "snapshot pointing") return pointing.compare(clockSeconds(), mount);
    if (line.startsWith("snapshot zone ")) {
      String setting = line.substring(14);
      uint8_t zone = 0, dst = 0;
      bool known = setting != "clear";
      if (known) {
        const char *start = setting.c_str();
        char *end;
        long hours = strtol(start, &end, 10);
        if (start == end || hours < -12 || hours > 14 || (strcmp(end, " 0") && strcmp(end, " 1")))
          return "{\"status\":\"expected_standard_offset_hours_and_dst_0_or_1\"}";
        zone = static_cast<uint8_t>(hours); dst = end[1] - '0';
      }
      SetupSnapshot record;
      String state = journal.load(record);
      if (state != "ok" && state != "empty" && state != "incomplete_record") return "{\"status\":\"" + state + "\"}";
      if (state != "ok") {
        record.savedUtc = record.mountUtc = clockSeconds(); record.mount = mount.settings;
        record.observation = observation();
        if (record.observation.good()) record.lastGood = record.observation;
      }
      if (state != "ok" || record.hcZoneKnown != known || record.hcZoneByte != zone || record.hcDstByte != dst) {
        record.hcZoneKnown = known; record.hcZoneByte = zone; record.hcDstByte = dst;
        if (!journal.commit(record)) return "{\"status\":\"eeprom_write_failed\"}";
      }
    } else if (line.startsWith("snapshot read ")) {
      String age = line.substring(14);
      char *end;
      unsigned long long value = strtoull(age.c_str(), &end, 10);
      if (!age.length() || !isdigit(age[0]) || *end || value > UINT32_MAX)
        return "{\"status\":\"invalid_max_age\"}";
      maxAge = value;
    } else if (line == "snapshot save") {
      String status = saveSnapshot(mount.settings, false);
      if (status != "ok") return "{\"status\":\"" + status + "\"}";
    } else if (line == "snapshot live") {
      return "{\"status\":\"ok\",\"timezone\":\"UTC\",\"rtc_utc\":" + utcNumber(clockSeconds())
        + ",\"observation\":" + fixJson(observation()) + "}";
    } else if (line != "snapshot read") return "{\"status\":\"unknown_command\"}";

    SetupSnapshot record;
    String status = journal.load(record);
    if (status != "ok") return "{\"status\":\"" + status + "\"}";
    String json = snapshotJson(record, clockSeconds(), maxAge);
    if (line == "snapshot save") {
      String result = pointing.save(record.savedUtc, mount, record.generation);
      json.remove(json.length()-1);
      json += ",\"pointing_status\":\"" + result + "\"}";
    }
    return json;
  }

  void clearTransaction() { staged = 0; }

  String status() {
    RtcDateTime utc;
    bool trusted = clockRead(utc);
    String result = "sham=1 aux_gpio=off nav_pvt=" + String(nav.samples);
    result += " gps_fresh=" + String(nav.fresh(millis()));
    result += " gps_fix=" + String(nav.fresh(millis()) && nav.positionValid);
    result += " gps_sv_used=" + String(nav.satellites);
    result += " site=";
    result += manualSite ? "manual" : nav.fresh(millis()) && nav.positionValid ? "gnss" : "unavailable";
    result += " rtc=";
    result += trusted ? "valid" : rtc.LastError() ? "unavailable" : "unset";
    return result;
  }

  String setSite(const String &arguments) {
    if (arguments == "clear") { manualSite = false; return "OK site=automatic"; }
    const char *start = arguments.c_str();
    char *split, *end;
    double lat = strtod(start, &split);
    if (split == start || *split != ' ') return "ERR expected latitude longitude";
    double lon = strtod(split, &end);
    if (end == split || *end || !isfinite(lat) || !isfinite(lon)
        || fabs(lat) > 90 || fabs(lon) > 180) return "ERR invalid site";
    manualLat = lat; manualLon = lon; manualSite = true;
    return "OK site=manual";
  }

  size_t reply(const uint8_t *frame, size_t length, uint8_t *out) {
    const uint8_t dest = frame[3], cmd = frame[4];
    if (dest != 0xb0 && dest != 0xb2 && dest != 0xee) return 0;
    const size_t n = length - 6;
    uint8_t data[11] = {};
    size_t size = 0;
    bool gps = dest == 0xb0;
    bool fix = nav.fresh(millis()) && nav.positionValid;
    if (dest == 0xee) {
      // Private simulator management destination. Never forward it to a physical AUX bus.
      if (cmd == 1 && n == 6) {
        double lat = signedDegrees(frame + 5);
        if (fabs(lat) > 90) return 0;
        manualLat = lat; manualLon = signedDegrees(frame + 8); manualSite = true;
      } else if (cmd == 2 && !n) manualSite = false;
      else if (cmd == 3 && !n) { data[0] = syncClockFromGps(); size = 1; }
      else if (cmd == 4 && !n) {
        SetupSnapshot record;
        String state = journal.load(record);
        uint32_t now = clockSeconds();
        size = 1;
        if (state != "ok") data[0] = state == "empty" ? 1 : 5;
        else if (!record.lastGood.good()) data[0] = 1;
        else if (!now || now < record.lastGood.utc) data[0] = 2;
        else if (now - record.lastGood.utc > 86400) data[0] = 3;
        else {
          uint32_t age = now - record.lastGood.utc;
          data[1] = age >> 24; data[2] = age >> 16; data[3] = age >> 8; data[4] = age;
          encodeDegrees(record.lastGood.latE7 * 1e-7, data + 5);
          encodeDegrees(record.lastGood.lonE7 * 1e-7, data + 8);
          size = 11;
        }
      } else if (cmd == 5 && !n) { data[0] = manualSite ? 2 : fix ? 1 : 0; size = 1; }
      else if (cmd == 0xfe && !n) { memcpy(data, "CSIMGPS1", 8); size = 8; }
      else return 0;
    } else if (!gps && (cmd == 0x83 || cmd == 0x84 || cmd == 0xb3)) {
      if (!stageUtc(frame[2], cmd, frame + 5, n)) return 0;
    } else if (n) return 0;
    else if (cmd == 0xfe) {
      // Numeric GET_VER format used by AUX clients. Revisions belong to the emulator.
      data[0] = 1;
      data[1] = gps ? 1 : 2;
      size = 2;
    }
    else if (gps && cmd == 0x37) { data[0] = fix || manualSite; size = 1; }
    else if (gps && (cmd == 1 || cmd == 2)) {
      if (!manualSite && !fix) return 0;
      double deg = manualSite ? (cmd == 1 ? manualLat : manualLon)
                              : (cmd == 1 ? nav.latitude : nav.longitude) * 1e-7;
      encodeDegrees(deg, data);
      size = 3;
    } else if (cmd == 3 || cmd == 4 || cmd == 0x33 || (gps && cmd == 0x36)) {
      RtcDateTime utc;
      bool valid = false;
      if (gps && nav.fresh(millis()) && nav.timeValid && nav.year >= 2000 && nav.year <= 2099) {
        utc = RtcDateTime(nav.year, nav.month, nav.day, nav.hour, nav.minute, nav.second);
        valid = utc.IsValid();
      }
      if (!valid) valid = clockRead(utc);
      if (cmd == 0x36) { data[0] = valid; size = 1; }
      else if (!valid) return 0;
      else if (cmd == 3) { data[0] = utc.Month(); data[1] = utc.Day(); size = 2; }
      else if (cmd == 4) { data[0] = utc.Year() >> 8; data[1] = utc.Year(); size = 2; }
      else { data[0] = utc.Hour(); data[1] = utc.Minute(); data[2] = utc.Second(); size = 3; }
    } else return 0;
    out[0] = 0x3b; out[1] = size + 3; out[2] = dest; out[3] = frame[2]; out[4] = cmd;
    memcpy(out + 5, data, size);
    uint8_t sum = 0;
    for (size_t i = 1; i < size + 5; ++i) sum += out[i];
    out[size + 5] = -sum;
    return size + 6;
  }
private:
  NavPvt nav;
  BoardEeprom eeprom;
  BenchPointing pointing{eeprom};
  SnapshotJournal<BoardEeprom> journal{eeprom};
  uint32_t lastAutoCheck = 0;
  ShamSettings lastSettings;
  bool settingsDirty = false;
  uint32_t saveSettingsAt = 0;
  uint32_t clockSeconds() {
    RtcDateTime t;
    return clockRead(t) ? t.Unix32Time() : 0;
  }
  FixSample observation() const {
    FixSample s;
    if (!nav.fresh(millis())) return s;
    s.present = 1; s.fixType = nav.fixType; s.positionValid = nav.positionValid;
    s.satellites = nav.satellites; s.hAccMm = nav.horizontalAccuracyMm; s.pDop100 = nav.pDop100;
    if (s.positionValid) { s.latE7 = nav.latitude; s.lonE7 = nav.longitude; }
    if (nav.timeValid && nav.year >= 2000 && nav.year <= 2099) {
      RtcDateTime t(nav.year, nav.month, nav.day, nav.hour, nav.minute, nav.second);
      if (t.IsValid()) s.utc = t.Unix32Time();
    }
    return s;
  }
  String saveSnapshot(const ShamSettings &settings, bool automatic) {
    SetupSnapshot record;
    String state = journal.load(record);
    if (state != "ok" && state != "empty" && state != "incomplete_record") return state;
    FixSample sample = observation();
    bool newer = sample.good() && sample.utc > record.lastGood.utc;
    if (automatic && (!newer || sample.utc - record.lastGood.utc < 900)) return "unchanged";
    if (newer) record.lastGood = sample;
    record.observation = sample;
    record.savedUtc = clockSeconds();
    if (!automatic || state != "ok") {
      record.mount = settings; record.mountUtc = record.savedUtc;
    }
    return journal.commit(record) ? "ok" : "eeprom_write_failed";
  }
  RtcDS3231<TwoWire> rtc{Wire};
  uint32_t lastPoll = 0, lastPart = 0;
  uint8_t staged = 0, owner = 0, month = 0, day = 0, hour = 0, minute = 0, second = 0;
  uint16_t year = 0;
  bool manualSite = false;
  double manualLat = 0, manualLon = 0;
  static void encodeDegrees(double deg, uint8_t *data) {
    uint32_t ticks = static_cast<uint32_t>(lround(deg * (16777216.0 / 360.0)));
    data[0] = ticks >> 16; data[1] = ticks >> 8; data[2] = ticks;
  }
  uint8_t syncClockFromGps() {
    if (staged) return 3;
    FixSample gps = observation();
    if (!gps.utc) return 1;
    RtcDateTime requested;
    requested.InitWithUnix32Time(gps.utc + (millis() - nav.lastMs) / 1000);
    return writeClock(requested) ? 0 : 2;
  }
  static double signedDegrees(const uint8_t *p) {
    int32_t raw = (int32_t(p[0]) << 16) | (int32_t(p[1]) << 8) | p[2];
    if (raw >= 0x800000) raw -= 0x1000000;
    return raw * (360.0 / 16777216.0);
  }
  bool clockRead(RtcDateTime &utc) {
    if (!rtc.IsDateTimeValid()) return false;
    utc = rtc.GetDateTime();
    return !rtc.LastError() && utc.IsValid() && utc.Year() <= 2099;
  }
  bool stageUtc(uint8_t source, uint8_t cmd, const uint8_t *data, size_t n) {
    if (staged && source != owner) return false;
    if (cmd == 0x83 && n == 2 && data[0] >= 1 && data[0] <= 12 && data[1] >= 1 && data[1] <= 31) {
      month = data[0]; day = data[1]; staged |= 1;
    } else if (cmd == 0x84 && n == 2 && data[0] * 256 + data[1] >= 2000 && data[0] * 256 + data[1] <= 2099) {
      year = data[0] * 256 + data[1]; staged |= 2;
    } else if (cmd == 0xb3 && n == 3 && data[0] < 24 && data[1] < 60 && data[2] < 60) {
      hour = data[0]; minute = data[1]; second = data[2]; staged |= 4;
    } else { clearTransaction(); return false; }
    owner = source; lastPart = millis();
    if (staged != 7) {
      RtcDateTime previous;
      if (!clockRead(previous)) {
        if (rtc.LastError()) { clearTransaction(); return false; }
        return true; // An unset RTC needs all fields before it can supply trusted UTC.
      }
      if (!(staged & 1)) { month = previous.Month(); day = previous.Day(); }
      if (!(staged & 2)) year = previous.Year();
      if (!(staged & 4)) { hour = previous.Hour(); minute = previous.Minute(); second = previous.Second(); }
    }
    clearTransaction();
    return writeClock(RtcDateTime(year, month, day, hour, minute, second));
  }
  bool writeClock(const RtcDateTime &requested) {
    RtcDateTime actual;
    if (!requested.IsValid()) return false;
    rtc.SetDateTime(requested);
    if (rtc.LastError() || !clockRead(actual)) return false;
    return actual == requested || actual.TotalSeconds() == requested.TotalSeconds() + 1;
  }
};
