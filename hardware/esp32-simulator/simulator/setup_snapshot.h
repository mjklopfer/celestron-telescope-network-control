// Schema 1, little endian on ESP32. Slots alternate so the previous commit survives a cut.
#pragma once
#include <stddef.h>
#include <string.h>
#include "aux_simulator.h"

struct __attribute__((packed)) FixSample {
  uint32_t utc = 0, hAccMm = 0;
  int32_t latE7 = 0, lonE7 = 0;
  uint16_t pDop100 = 0;
  uint8_t fixType = 0, satellites = 0, positionValid = 0, present = 0;
  bool good() const {
    return present && utc && positionValid && fixType == 3 && satellites >= 4 &&
           hAccMm > 0 && hAccMm <= 25000 && pDop100 > 0 && pDop100 <= 500;
  }
};

struct SetupSnapshot {
  uint32_t magic = 0x31535443; // CTS1
  uint32_t generation = 0, savedUtc = 0, mountUtc = 0;
  FixSample observation;
  uint8_t hcZoneByte = 0, hcDstByte = 0; // Original schema reserved these two bytes.
  FixSample lastGood;
  uint8_t hcZoneKnown = 0, reserved = 0; // Older records read as unconfigured.
  ShamSettings mount;
  uint32_t crc = 0;
};
static_assert(sizeof(FixSample) == 22 && sizeof(ShamSettings) == 12 &&
              offsetof(SetupSnapshot, hcZoneByte) == 38 && offsetof(SetupSnapshot, lastGood) == 40 &&
              offsetof(SetupSnapshot, hcZoneKnown) == 62 && offsetof(SetupSnapshot, mount) == 64 &&
              offsetof(SetupSnapshot, crc) == 76 && sizeof(SetupSnapshot) == 80, "Incompatible EEPROM layout");

inline const char *siteState(const FixSample &fix, uint32_t now, uint32_t maxAge) {
  if (!fix.good()) return "no_good_fix";
  if (!now) return "rtc_untrusted";
  if (now < fix.utc) return "rtc_before_fix";
  return now - fix.utc <= maxAge ? "recent" : "stale";
}

struct PointingSnapshot {
  uint32_t magic = 0x31505443; // CTP1
  uint32_t generation = 0, utc = 0, setupGeneration = 0;
  uint32_t bootId = 0, encoderRevision = 0;
  uint32_t encoder[2] = {};
  int16_t compass[3] = {};
  uint8_t compassValid = 0, movingAxes = 0;
  uint32_t crc = 0;
};
static_assert(sizeof(PointingSnapshot) == 44, "Unexpected pointing schema layout");

template<class Record>
inline uint32_t snapshotCrc(const Record &record) {
  const uint8_t *p = reinterpret_cast<const uint8_t *>(&record);
  uint32_t crc = ~uint32_t(0);
  for (size_t i = 0; i < offsetof(Record, crc); ++i) {
    crc ^= p[i];
    for (unsigned bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
  }
  return ~crc;
}

template<class Storage, class Record = SetupSnapshot, unsigned base = 0x0f00>
class SnapshotJournal {
  Storage &storage;
  static constexpr unsigned stride = 128;
  int newest = -1;
  bool occupied[2] = {};
public:
  explicit SnapshotJournal(Storage &s) : storage(s) {}
  // No EEPROM initialization or erase on read. Fail closed on unknown content.
  const char *load(Record &result) {
    newest = -1;
    occupied[0] = occupied[1] = false;
    bool damaged = false;
    for (int slot = 0; slot < 2; ++slot) {
      uint8_t bytes[stride];
      if (!storage.read(base + stride * slot, bytes, sizeof bytes)) return "eeprom_unavailable";
      bool blank = true;
      for (auto b : bytes) if (b != 0xff) blank = false;
      if (blank) continue;
      Record candidate;
      memcpy(&candidate, bytes, sizeof candidate);
      const uint32_t signature = Record{}.magic;
      if (candidate.magic != signature) {
        // Power can fail while the first bytes of a virgin slot are being written.
        size_t prefix = 0;
        while (prefix < sizeof signature && bytes[prefix] == uint8_t(signature >> (prefix*8))) ++prefix;
        bool partial = prefix > 0;
        for (size_t i = prefix; i < stride; ++i) if (bytes[i] != 0xff) partial = false;
        if (partial) damaged = true;
        else occupied[slot] = true;
        continue;
      }
      if (bytes[stride-1] != 0xa5 || candidate.crc != snapshotCrc(candidate)) {
        damaged = true;
        continue;
      }
      if (newest < 0 || int32_t(candidate.generation - result.generation) > 0) {
        newest = slot;
        result = candidate;
      }
    }
    if (newest >= 0) return "ok";
    if (occupied[0] || occupied[1]) return "unknown_eeprom_contents";
    return damaged ? "incomplete_record" : "empty";
  }
  // Call only after a successful load or a positively identified empty journal.
  bool commit(Record &record) {
    unsigned slot = newest == 0 ? 1 : 0;
    if (occupied[slot]) return false;
    unsigned start = base + slot * stride;
    ++record.generation;
    record.crc = snapshotCrc(record);
    const uint8_t invalid = 0xff, committed = 0xa5;
    Record check;
    uint8_t marker;
    return storage.write(start + stride-1, &invalid, 1) &&
           storage.write(start, reinterpret_cast<const uint8_t *>(&record), sizeof record) &&
           storage.read(start, reinterpret_cast<uint8_t *>(&check), sizeof check) &&
           !memcmp(&check, &record, sizeof record) &&
           storage.write(start + stride-1, &committed, 1) &&
           storage.read(start + stride-1, &marker, 1) && marker == committed;
  }
};
