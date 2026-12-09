// Optional bench transport for the buffered UART1 circuit in ESP32-ACCESSORY-WIRING.md.
// USB selects the role per boot. In the default simulator role these pins stay untouched.
#pragma once
#include <Arduino.h>

class WiredAux {
public:
  enum Mode { Simulator, Mount, Programming };
  Mode mode = Simulator;
  uint32_t baud = 19200;
  void select(Mode next) {
    if (mode != Simulator) { Serial1.end(); digitalWrite(32, HIGH); }
    mode = next;
    baud = 19200;
    if (mode != Simulator) {
      digitalWrite(32, HIGH); pinMode(32, OUTPUT);
      pinMode(35, INPUT);
      Serial1.setRxBufferSize(4096);
      Serial1.begin(baud, SERIAL_8N2, 26, 25);
    }
  }
  void setBaud(uint32_t value) {
    if (mode != Simulator) { Serial1.flush(); Serial1.updateBaudRate(value); }
    baud = value;
  }
  bool write(const uint8_t *data, size_t length) {
    uint32_t start = micros();
    while (!digitalRead(35)) {
      if (micros() - start >= 20000) return false;
      delayMicroseconds(20);
    }
    digitalWrite(32, LOW);
    delayMicroseconds(100);
    size_t written = Serial1.write(data, length);
    Serial1.flush();
    digitalWrite(32, HIGH);
    return written == length;
  }
};
