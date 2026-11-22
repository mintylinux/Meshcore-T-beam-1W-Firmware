# T-Beam 1W SX1262 — Firmware Upgrade Guide

This document covers everything needed when rebasing our T-Beam 1W variant onto a new upstream MeshCore release. Follow this checklist to avoid breaking things.

---

## Step 1: Rebase onto upstream

```bash
git fetch upstream
git checkout add-tbeam-1w-sx1262
git rebase upstream/main
```

Resolve any conflicts in the files we modify (see "Our Modified Files" below).

---

## Step 2: Verify our custom files are intact

### Files we OWN (created by us):
- `variants/lilygo_tbeam_1w_SX1262/platformio.ini` — build configs for all 4 targets
- `variants/lilygo_tbeam_1w_SX1262/target.cpp` — radio init, fan control, board setup
- `variants/lilygo_tbeam_1w_SX1262/target.h` — header with function declarations
- `t-beam-1w.json` — custom board definition
- `CHANGELOG.md` — our release history

### Files we MODIFY in upstream:
- `src/helpers/esp32/TBeamBoard.h` — T-Beam 1W pin definitions, fan forward declarations, `onBeforeTransmit()` override
- `src/helpers/esp32/TBeamBoard.cpp` — may conflict if upstream changes T-Beam init
- `examples/simple_repeater/main.cpp` — `update_fan_control()` call in loop
- `examples/companion_radio/main.cpp` — `update_fan_control()` call in loop
- `examples/simple_room_server/main.cpp` — `update_fan_control()` call in loop

---

## Step 3: Verify critical settings

### platformio.ini — Required build flags:
```ini
-D TBEAM_1W_SX1262
-D USE_SX1262
-D SX126X_CURRENT_LIMIT=140
-D SX126X_RX_BOOSTED_GAIN=1
-D SX126X_MAX_POWER=22
-D SX126X_PA_RAMP_TIME=0x06          # 1700µs — LilyGo says >800µs
-D SX126X_REGISTER_PATCH=1           # Stable noise floor
-D RADIO_CLASS=CustomSX1262
-D WRAPPER_CLASS=CustomSX1262Wrapper
-D DISPLAY_CLASS=SH1106Display
-D LORA_TX_POWER=22
-D P_FAN_CTRL=41
-D BATTERY_MIN_MILLIVOLTS=6000
-D BATTERY_MAX_MILLIVOLTS=8400
-D BATTERY_SERIES_CELLS=2
```

### platformio.ini — Partition table:
```ini
board_build.partitions = default_16MB.csv
```
**DO NOT** use `min_spiffs.csv` — the T-Beam 1W has 16MB flash.

### platformio.ini — BLE Companion debug flags:
**MUST be commented out for release builds:**
```ini
;  -D BLE_DEBUG_LOGGING=1
;  -D MESH_PACKET_LOGGING=8
;  -D MESH_DEBUG=1
;  -D GPS_NMEA_DEBUG=1
```
Leaving these enabled causes boot loops due to BLE stack resource contention.

### t-beam-1w.json — Board variant:
```json
"variant": "esp32s3"
```

---

## Step 4: Verify fan control

### target.cpp — Temperature thresholds:
```cpp
static const float FAN_ON_TEMP_C  = 45.0;  // Fan ON at ≥45°C
static const float FAN_OFF_TEMP_C = 41.0;  // Fan OFF below 41°C (hysteresis)
static const uint32_t FAN_MIN_RUN_MS = 5000; // Minimum 5 second runtime
```

### target.cpp — temperatureRead() guard:
```cpp
// Throttle temp reads to once per second
static uint32_t lastTempCheck = 0;
if (millis() - lastTempCheck < 1000) return;
lastTempCheck = millis();

float temp = temperatureRead();

// Guard against invalid readings
if (temp < -20 || temp > 120) return;
```
**This guard is critical** — without it, some ESP32-S3 chips crash on `temperatureRead()`.

### Fan NOT TX-triggered:
The fan is temperature-based only. `onBeforeTransmit()` in TBeamBoard.h should NOT call `activate_fan()`:
```cpp
void onBeforeTransmit() override{
    digitalWrite(P_LORA_TX_LED, LOW);
    // Fan is now temperature-based, not TX-triggered
}
```

### Fan in ALL main loops:
Verify `update_fan_control()` is called in:
- `examples/simple_repeater/main.cpp` → `loop()`
- `examples/companion_radio/main.cpp` → `loop()`
- `examples/simple_room_server/main.cpp` → `loop()`

Pattern:
```cpp
#if defined(TBEAM_1W_SX1262) && defined(P_FAN_CTRL)
  update_fan_control();  // Temperature-based fan control
#endif
```

---

## Step 5: Build all 4 targets

```bash
pio run -e T_Beam_1W_SX1262_repeater \
        -e T_Beam_1W_SX1262_room_server \
        -e T_Beam_1W_SX1262_companion_radio_usb \
        -e T_Beam_1W_SX1262_companion_radio_ble
```

All 4 must show `SUCCESS`.

---

## Step 6: Create merged bins

### ⚠️ CRITICAL — Do NOT use `--flash_mode` or `--flash_freq`

**WRONG (causes boot loop):**
```bash
esptool.py --chip esp32s3 merge_bin -o output.bin \
    --flash_mode qio --flash_freq 80m --flash_size 16MB \
    0x0 bootloader.bin 0x8000 partitions.bin 0x10000 firmware.bin
```

**CORRECT:**
```bash
esptool.py --chip esp32s3 merge_bin -o output.bin \
    --flash_size 16MB \
    0x0 bootloader.bin 0x8000 partitions.bin 0x10000 firmware.bin
```

The `--flash_mode qio` and `--flash_freq 80m` flags corrupt the bootloader header, causing the device to fail to boot. Let the bootloader use its own built-in flash parameters.

### Merge all 4:
```bash
for env in repeater room_server companion_radio_usb companion_radio_ble; do
    case $env in
        repeater) label="Repeater" ;;
        room_server) label="RoomServer" ;;
        companion_radio_usb) label="CompanionUSB" ;;
        companion_radio_ble) label="CompanionBLE" ;;
    esac
    esptool.py --chip esp32s3 merge_bin \
        -o release/T-Beam-1W-${label}-vX.Y.Z-merged.bin \
        --flash_size 16MB \
        0x0 .pio/build/T_Beam_1W_SX1262_${env}/bootloader.bin \
        0x8000 .pio/build/T_Beam_1W_SX1262_${env}/partitions.bin \
        0x10000 .pio/build/T_Beam_1W_SX1262_${env}/firmware.bin
done
```

### Flash offsets:
| File | Offset |
|------|--------|
| bootloader.bin | 0x0000 |
| partitions.bin | 0x8000 |
| firmware.bin | 0x10000 |

---

## Step 7: Test before release

### Flash test (merged bin):
```bash
esptool.py --chip esp32s3 --port /dev/ttyACM0 erase_flash
esptool.py --chip esp32s3 --port /dev/ttyACM0 write_flash 0x0 release/T-Beam-1W-Repeater-vX.Y.Z-merged.bin
```

### If device won't respond (boot loop):
Hold **BOOT** button + press **RESET** to enter download mode, then erase and reflash.

### Flash test (individual files — fallback):
```bash
esptool.py --chip esp32s3 --port /dev/ttyACM0 write_flash \
    0x0 .pio/build/T_Beam_1W_SX1262_repeater/bootloader.bin \
    0x8000 .pio/build/T_Beam_1W_SX1262_repeater/partitions.bin \
    0x10000 .pio/build/T_Beam_1W_SX1262_repeater/firmware.bin
```

### Verify on device:
- [ ] OLED displays MeshCore UI
- [ ] Serial output shows boot messages (115200 baud)
- [ ] Fan activates when MCU temp reaches 45°C
- [ ] LoRa radio initializes (check serial for radio init success)
- [ ] GPS locks (if outdoors)

---

## Step 8: Release

### Release naming format:
```
T-Beam-1W-Repeater-vX.Y.Z-merged.bin
T-Beam-1W-RoomServer-vX.Y.Z-merged.bin
T-Beam-1W-CompanionUSB-vX.Y.Z-merged.bin
T-Beam-1W-CompanionBLE-vX.Y.Z-merged.bin
```

### GitHub release:
```bash
gh release create vX.Y.Z \
    release/T-Beam-1W-Repeater-vX.Y.Z-merged.bin \
    release/T-Beam-1W-RoomServer-vX.Y.Z-merged.bin \
    release/T-Beam-1W-CompanionUSB-vX.Y.Z-merged.bin \
    release/T-Beam-1W-CompanionBLE-vX.Y.Z-merged.bin \
    --repo mintylinux/Meshcore-T-beam-1W-Firmware \
    --title "T-Beam 1W SX1262 vX.Y.Z" \
    --notes "Based on MeshCore vX.Y.Z"
```

---

## Common Pitfalls

| Problem | Cause | Fix |
|---------|-------|-----|
| Boot loop (all builds) | `--flash_mode qio --flash_freq 80m` in merge command | Remove those flags from merge_bin |
| Boot loop (BLE only) | Debug flags enabled | Comment out BLE_DEBUG_LOGGING, MESH_DEBUG, etc. |
| Boot loop (random) | Unguarded `temperatureRead()` | Add throttle + range guard |
| Fan runs on every TX | TX-triggered fan code in `onBeforeTransmit()` | Remove, use temperature-based only |
| Fan never turns off | `update_fan_control()` not in main loop | Add to all 3 example main.cpp loops |
| No OLED display | Wrong board variant in JSON | Use `"variant": "esp32s3"` |
| Radio init fails | Missing LDO enable or wrong pin definitions | Verify P_LORA_LDO_EN=40, P_LORA_CTRL=21 |
| Wrong battery reading | ADC not configured for 2S 18650 | Verify BATTERY_MIN/MAX_MILLIVOLTS and SERIES_CELLS=2 |
