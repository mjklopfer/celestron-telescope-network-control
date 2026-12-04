#pragma once
#include "bench_snapshot.h"

class BenchPointing {
  SnapshotJournal<BoardEeprom, PointingSnapshot, 0xe00> journal;
  uint32_t bootId = 0, lastPoll = 0, sampled = 0;
  bool configured = false, valid = false;
  int16_t xyz[3] = {};
  bool readReg(uint8_t reg, uint8_t *out, size_t n) {
    Wire.beginTransmission(0x2c); Wire.write(reg);
    if (Wire.endTransmission(false) || Wire.requestFrom(uint8_t(0x2c), n) != n) return false;
    for (size_t i = 0; i < n; ++i) out[i] = Wire.read();
    return true;
  }
  PointingSnapshot capture(uint32_t utc, const AuxSimulator &mount) const {
    PointingSnapshot r;
    r.utc = utc; r.bootId = bootId; r.encoderRevision = mount.encoderReferenceRevision;
    for (int i = 0; i < 2; ++i) {
      r.encoder[i] = AuxSimulator::count(mount.position[i]);
      if (mount.movingTo[i] || mount.speed[i] != 0) r.movingAxes |= 1 << i;
    }
    r.compassValid = valid && millis() - sampled < 1500;
    if (r.compassValid) memcpy(r.compass, xyz, sizeof xyz);
    return r;
  }
public:
  explicit BenchPointing(BoardEeprom &storage) : journal(storage) {}
  void begin() { bootId = esp_random(); }
  void service(uint32_t now) {
    if (now-lastPoll < (configured ? 250u : 2000u)) return;
    lastPoll = now;
    uint8_t status, raw[6];
    if (!configured) {
      if (!readReg(0, &status, 1) || status != 0x80) return;
      Wire.beginTransmission(0x2c); Wire.write(0x0a); Wire.write(0x01);
      configured = Wire.endTransmission() == 0;
      return;
    }
    if (!readReg(9, &status, 1)) { valid = configured = false; return; }
    if (status & 2) { valid = false; return; }
    if (!(status & 1)) return;
    if (!readReg(1, raw, 6)) { valid = configured = false; return; }
    for (int i = 0; i < 3; ++i) xyz[i] = int16_t(raw[2*i] | uint16_t(raw[2*i+1]) << 8);
    valid = true; sampled = now;
  }
  String save(uint32_t utc, const AuxSimulator &mount, uint32_t setupGeneration) {
    PointingSnapshot previous;
    String state = journal.load(previous);
    if (state != "ok" && state != "empty" && state != "incomplete_record") return state;
    auto r = capture(utc, mount);
    r.generation = previous.generation; r.setupGeneration = setupGeneration;
    return journal.commit(r) ? "ok" : "eeprom_write_failed";
  }
  String compare(uint32_t utc, const AuxSimulator &mount) {
    PointingSnapshot saved;
    String state = journal.load(saved);
    if (state != "ok") return "{\"status\":\"" + state + "\"}";
    const auto current = capture(utc, mount);
    bool same = saved.bootId == current.bootId && saved.encoderRevision == current.encoderRevision;
    String s = "{\"status\":\"ok\",\"source\":\"sham\",\"setup_generation\":" + String(saved.setupGeneration);
    s += ",\"captured_utc\":" + utcNumber(saved.utc) + ",\"elapsed_s\":";
    s += saved.utc && utc >= saved.utc ? String(utc-saved.utc) : String("null");
    s += ",\"saved_encoder_counts\":[" + String(saved.encoder[0]) + "," + String(saved.encoder[1]) + "]";
    s += ",\"current_encoder_counts\":[" + String(current.encoder[0]) + "," + String(current.encoder[1]) + "]";
    s += ",\"saved_compass_xyz\":";
    s += saved.compassValid ? "[" + String(saved.compass[0]) + "," + String(saved.compass[1]) + "," + String(saved.compass[2]) + "]" : String("null");
    double normA = 0, normB = 0, dot = 0;
    for (int i = 0; i < 3; ++i) {
      double a = saved.compass[i], b = current.compass[i]; normA += a*a; normB += b*b; dot += a*b;
    }
    bool mag = saved.compassValid && current.compassValid && normA > 0 && normB > 0;
    s += ",\"magnetic_vector_change_deg\":";
    s += mag ? String(acos(fmax(-1., fmin(1., dot / sqrt(normA * normB)))) * 180. / PI, 2) : String("null");
    s += ",\"encoder_delta_deg\":";
    if (same) {
      s += "[";
      for (int i = 0; i < 2; ++i) {
        int32_t delta = int32_t((current.encoder[i] - saved.encoder[i] + 0x800000) & 0xffffff) - 0x800000;
        if (i) s += ",";
        s += String(delta * (360. / 16777216.), 6);
      }
      s += "]";
    } else s += "null";
    s += ",\"reference_state\":\""; s += same ? "continuous" : "unverified_after_reset_or_rebase";
    s += "\",\"saved_moving_axes\":" + String(saved.movingAxes) + ",\"current_moving_axes\":" + String(current.movingAxes);
    return s + ",\"estimate\":\"last_known_mount_position\",\"alignment_verified\":false}";
  }
};
