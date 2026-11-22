# Changelog — T-Beam 1W SX1262 Firmware

## v1.18.0 - Unreleased

Based on MeshCore v1.18.0 (upstream release commit 81dbae59).

### Changes
- Integrated upstream 1.18.0 while retaining the custom `T_Beam_1W_SX1262_*` targets.
- Preserved the upgrade guide's radio, display, GPS, 16MB flash, 2S battery, and temperature-only fan settings.
- Applied the configured 1700µs PA ramp after every transmit-power change, including radio initialization.
- Enabled RadioLib RF-switch control of the RX LNA on GPIO 21.
- Kept the generic `esp32s3` Arduino variant despite upstream's new board definition.
- Enabled the explicit USB companion interface required by upstream 1.18.0.
- Passed the RTC to the updated GPS provider and supplied upstream's 2S UI battery limits.
- Removed flash-mode/frequency overrides from T-Beam merged images, preserving bootloader headers.
- Release packaging includes merged images, application-only images, and matching separate flash components for all four targets.
- Hardware validation: all four targets tested successfully by the maintainer on 2026-11-22.

## v1.17.1 - 2026-08-28

Based on MeshCore v1.17.1 (upstream main)

### Changes
- **Rebased onto MeshCore v1.17.1** — all upstream improvements since v1.15.0
- **PA ramp time fix (#3)**: Increased from 0x05 (800µs) to 0x06 (1700µs) per LilyGo recommendation for >800µs PA stabilization
- **Temperature-based fan control**: Fan now activates based on MCU temperature instead of every transmission
  - Fan ON at ≥45°C
  - Fan OFF below 41°C (hysteresis)
  - Minimum 5 second runtime
  - Active in all builds (Repeater, Room Server, Companion USB/BLE)
- **SX126X_REGISTER_PATCH=1** for more stable SX1262 noise floor
- **USE_SX1262** build flag added
- **default_16MB.csv** partitions — uses full 16MB flash
- **Board JSON** uses generic esp32s3 variant for reliable builds

## v1.15.0 - 2026-04-18

Based on MeshCore v1.15.0 (upstream dev)

### Changes
- Initial release with temperature-based fan thermostat (ON at 45°C, OFF below 41°C, 5s min runtime)
- Added SX126X_REGISTER_PATCH=1 for stable SX1262 noise floor
- Added USE_SX1262 build flag
- Added T_Beam_1W_SX1262_companion_radio_usb build target
- Switched from min_spiffs.csv to default_16MB.csv for full 16MB flash
- Fixed boards/t_beam_1w.json to use generic Arduino esp32s3 variant
- Fan control integrated in all three runtime loops (Repeater, Companion, Room Server)
- ADC-based battery voltage reading for 2S 18650 configuration

## v1.14.1 - 2026-04-10

Based on MeshCore dev branch

### Changes
- Initial T-Beam 1W SX1262 board support
- Custom SX1262 wrapper with 1W PA control (LDO enable, LNA switching, TX LED)
- SH1106 OLED display support
- GPS with persistent mode and 9600 baud
- Cooling fan control on GPIO 41
- Dual 18650 battery monitoring (6.0V-8.4V range)
- Build targets: Repeater, Room Server, Companion BLE, ESPNow Bridge
