#include "simulator/setup_snapshot.h"
#include <cassert>
#include <cstdio>

struct Memory {
  uint8_t bytes[4096];
  int writable = 4096;
  Memory() { memset(bytes, 0xff, sizeof bytes); }
  bool read(unsigned addr, uint8_t *out, size_t n) {
    assert(addr + n <= sizeof bytes);
    memcpy(out, bytes + addr, n); return true;
  }
  bool write(unsigned addr, const uint8_t *data, size_t n) {
    assert(addr >= 0xf00 && addr + n <= sizeof bytes);
    for (size_t i = 0; i < n; ++i) {
      if (!writable) return false;
      --writable; bytes[addr+i] = data[i];
    }
    return true;
  }
};

int main() {
  Memory m;
  SnapshotJournal<Memory> journal(m);
  SetupSnapshot saved;
  assert(!strcmp(journal.load(saved), "empty"));
  saved.lastGood.present = saved.lastGood.positionValid = 1;
  saved.lastGood.fixType = 3; saved.lastGood.satellites = 8;
  saved.lastGood.utc = 100000; saved.lastGood.hAccMm = 1000; saved.lastGood.pDop100 = 250;
  saved.mount.backlash[1][0] = 17; saved.mount.cordwrap = 255;
  assert(!strcmp(siteState(saved.lastGood, 0, 3600), "rtc_untrusted"));
  assert(!strcmp(siteState(saved.lastGood, 99999, 3600), "rtc_before_fix"));
  assert(!strcmp(siteState(saved.lastGood, 103600, 3600), "recent"));
  assert(!strcmp(siteState(saved.lastGood, 103601, 3600), "stale"));
  FixSample poor = saved.lastGood; poor.hAccMm = 25001;
  assert(!poor.good()); poor = saved.lastGood; poor.pDop100 = 501;
  assert(!poor.good()); poor = saved.lastGood; poor.fixType = 2; assert(!poor.good());
  assert(journal.commit(saved));
  for (int cut = 0; cut < int(sizeof saved) + 2; ++cut) {
    Memory interrupted = m;
    SnapshotJournal<Memory> reboot(interrupted);
    SetupSnapshot next;
    assert(!strcmp(reboot.load(next), "ok"));
    next.mount.backlash[1][0] = 23;
    interrupted.writable = cut;
    assert(!reboot.commit(next));
    SetupSnapshot read;
    assert(!strcmp(reboot.load(read), "ok") && read.mount.backlash[1][0] == 17 && read.generation == 1);
  }
  assert(!strcmp(journal.load(saved), "ok")); saved.mount.backlash[1][0] = 23;
  assert(journal.commit(saved)); assert(!strcmp(journal.load(saved), "ok") && saved.generation == 2);
  m.bytes[0xf80+12] ^= 1;
  assert(!strcmp(journal.load(saved), "ok") && saved.generation == 1);
  m.bytes[0xf80] = 0x37;
  assert(!strcmp(journal.load(saved), "ok") && !journal.commit(saved));
  Memory foreign; foreign.bytes[0xf00] = 0;
  SnapshotJournal<Memory> other(foreign);
  assert(!strcmp(other.load(saved), "unknown_eeprom_contents"));
  puts("PASS quality, UTC age, interrupted writes, reboot, corrupt slot fallback and unknown contents");
}
