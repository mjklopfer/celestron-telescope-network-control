// Isolated peripheral bench. Commands arrive on USB UART0 at 115200, LF terminated.
#include <Arduino.h>
#include <Wire.h>
#include <RtcDS3231.h>

RtcDS3231<TwoWire> rtc(Wire);
constexpr int gpsRx = 16, gpsTx = 17;
uint32_t gpsBaud = 115200;
uint8_t sample[8192];
volatile uint32_t rxEdges = 0;
void IRAM_ATTR countRxEdge() { ++rxEdges; }

void busStatus() {
  // Count transitions independently of UART framing or baud rate.
  rxEdges = 0;
  attachInterrupt(digitalPinToInterrupt(gpsRx), countRxEdge, CHANGE);
  delay(1200);
  detachInterrupt(digitalPinToInterrupt(gpsRx));
  Serial.printf("BUS rx_edges_1200ms=%lu rx_level=%d sda_idle=%d scl_idle=%d ack=",
    (unsigned long)rxEdges, digitalRead(gpsRx), digitalRead(21), digitalRead(22));
  unsigned found = 0;
  for (uint8_t addr = 0x08; addr <= 0x77; ++addr) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.printf("%s0x%02X", found ? "," : "", addr);
      ++found;
    }
  }
  Serial.println(found ? "" : "none");
}

void captureGps(uint32_t baud) {
  if (baud != gpsBaud) {
    Serial2.updateBaudRate(baud);
    gpsBaud = baud;
  }
  delay(60);
  while (Serial2.available()) Serial2.read();
  // UBX-MON-VER read-only poll. Nothing is saved on the receiver.
  const uint8_t poll[] = {0xb5, 0x62, 0x0a, 0x04, 0, 0, 0x0e, 0x34};
  Serial2.write(poll, sizeof(poll));
  size_t count = 0;
  uint32_t start = millis();
  while (millis() - start < 1800 && count < sizeof(sample)) {
    while (Serial2.available() && count < sizeof(sample)) sample[count++] = Serial2.read();
    delay(1);
  }
  Serial.printf("GPS bytes=%u baud=%lu\n", unsigned(count), (unsigned long)baud);
  Serial.write(sample, count);
  Serial.println();
}

bool readRegs(uint8_t addr, uint8_t reg, uint8_t *out, size_t len) {
  Wire.beginTransmission(addr);
  Wire.write(reg);
  if (Wire.endTransmission(false) || Wire.requestFrom(addr, len) != len) return false;
  for (size_t i = 0; i < len; ++i) out[i] = Wire.read();
  return true;
}

bool writeReg(uint8_t addr, uint8_t reg, uint8_t value) {
  Wire.beginTransmission(addr);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0;
}

void compass() {
  uint8_t addr, id;
  if (readRegs(0x2c, 0, &id, 1) && id == 0x80) addr = 0x2c;
  else if (readRegs(0x0d, 0x0d, &id, 1) && id == 0xff) addr = 0x0d;
  else { Serial.println("MAG no supported chip ID at 0x2C/0x0D"); return; }
  bool p = addr == 0x2c;
  bool ok = p ? writeReg(addr, 0x0a, 0x01)
              : (writeReg(addr, 0x0b, 1) && writeReg(addr, 0x09, 0x01));
  if (!ok) { Serial.println("MAG configuration write failed"); return; }
  uint32_t start = millis();
  uint8_t status, xyz[6];
  while (millis() - start < 500) {
    if (!readRegs(addr, p ? 0x09 : 0x06, &status, 1)) break;
    if (status & 1) {
      if (!readRegs(addr, p ? 1 : 0, xyz, sizeof(xyz))) break;
      Serial.printf("MAG QMC5883%c addr=0x%02X raw_xyz=%d,%d,%d\n", p ? 'P' : 'L', addr,
        int16_t(xyz[0] | xyz[1] << 8), int16_t(xyz[2] | xyz[3] << 8), int16_t(xyz[4] | xyz[5] << 8));
      return;
    }
    delay(5);
  }
  Serial.println("MAG identified but no fresh sample");
}

void clockStatus() {
  bool trusted = rtc.IsDateTimeValid();
  if (!rtc.LastError()) {
    RtcDateTime t = rtc.GetDateTime();
    if (!rtc.LastError()) {
      Serial.printf("RTC 0x68 calendar=%04u-%02u-%02uT%02u:%02u:%02u oscillator_stop=%u calendar_valid=%u\n",
        t.Year(), t.Month(), t.Day(), t.Hour(), t.Minute(), t.Second(), !trusted, t.IsValid());
      return;
    }
  }
  Serial.printf("RTC no clock read at 0x68 i2c_error=%u\n", rtc.LastError());
}

void setup() {
  Serial.begin(115200);
  Serial2.setRxBufferSize(4096);
  Serial2.begin(gpsBaud, SERIAL_8N1, gpsRx, gpsTx);
  Wire.begin(21, 22, 100000);
  Wire.setTimeOut(30);
}

void loop() {
  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      line.trim();
      if (line == "STATUS") Serial.println("SENSOR_BENCH 1 GPS_RX=16 GPS_TX=17 SDA=21 SCL=22");
      else if (line == "BUS") busStatus();
      else if (line == "RTC") clockStatus();
      else if (line == "MAG") compass();
      else if (line.startsWith("GPS ")) {
        const long rates[] = {4800, 9600, 19200, 38400, 57600, 115200, 230400, 460800};
        bool valid = false;
        for (long rate : rates) {
          if (line.substring(4) == String(rate)) { captureGps(rate); valid = true; break; }
        }
        if (!valid) Serial.println("ERROR unsupported GPS baud");
      } else Serial.println("ERROR expected STATUS, BUS, RTC, MAG or GPS <baud>");
      line = "";
    } else if (line.length() < 64) line += c;
  }
  delay(1);
}
