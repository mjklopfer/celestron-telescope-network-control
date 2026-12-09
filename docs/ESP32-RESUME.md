# ESP32 accessory controller handoff

For feature selection, pin reservations, backlash calibration and bench acceptance tests, see the [ESP32 feature design guide](ESP32-FEATURE-DESIGN-GUIDE.md).

## Working bench

The recorded 0.3.5 bench build identified both simulated motors separately in CFM. Both Bridge profiles reached the simulated axes, GPS and RTC. The DS3231 holds UTC. A two-byte-addressed EEPROM at 0x57 retains the mount setup, hand-controller standard-zone byte and separate DST flag. A saved fix and the zone settings survived an ESP32 restart. A separate pointing record flags an interrupted encoder reference. [Bench guide and evidence](../hardware/esp32-simulator/README.md)

## Resume the work

1. Use the [sensor bench](../hardware/esp32-sensor-bench/README.md) for independent UART and I²C checks.
2. Follow the [operator guide](USER-GUIDE.md#use-the-esp32-as-a-bench-telescope) for Bridge polling, explicit RTC synchronization and setup recall.
3. Run the three portable C++ tests in the simulator directory. Use the firmware guide's identity-checked probes on the sham endpoint.
4. Test RTC holdover with main power removed. Calibrate the compass in its installed orientation. Check any recovered pointing estimate optically.
5. Build and validate the [physical AUX interface](ESP32-ACCESSORY-WIRING.md). Check levels, BUSY handling and address conflicts before read-only testing with a mount. Physical AUX, hand-controller compatibility and real alignment recovery are open.

[Architecture decisions](ARCHITECTURE-PLAN.md) · [HomeBrew review](HBG3-FIRMWARE-REVIEW.md) · [Roadmap](DEVELOPMENT-ROADMAP.md)
