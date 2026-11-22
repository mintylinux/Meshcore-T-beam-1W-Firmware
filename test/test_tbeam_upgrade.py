"""Host checks: python3 -m unittest discover -s test -p test_tbeam_upgrade.py -v."""

import json
from pathlib import Path
import runpy
import shlex
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
VARIANT = ROOT / "variants/lilygo_tbeam_1w_SX1262"
TARGETS = ("repeater", "room_server", "companion_radio_usb", "companion_radio_ble")


class UpgradeGuideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = json.loads(subprocess.check_output(
            ["pio", "project", "config", "--json-output"], cwd=ROOT, text=True
        ))
        cls.config = {name: dict(options) for name, options in config}

    def test_required_settings_in_all_four_targets(self):
        required = {
            "TBEAM_1W_SX1262", "USE_SX1262", "SX126X_CURRENT_LIMIT=140",
            "SX126X_RX_BOOSTED_GAIN=1", "SX126X_MAX_POWER=22",
            "SX126X_PA_RAMP_TIME=0x06", "SX126X_REGISTER_PATCH=1",
            "RADIO_CLASS=CustomSX1262", "WRAPPER_CLASS=CustomSX1262Wrapper",
            "DISPLAY_CLASS=SH1106Display", "LORA_TX_POWER=22", "P_FAN_CTRL=41",
            "BATTERY_MIN_MILLIVOLTS=6000", "BATTERY_MAX_MILLIVOLTS=8400",
            "BATTERY_SERIES_CELLS=2", "BATT_MIN_MILLIVOLTS=6000",
            "BATT_MAX_MILLIVOLTS=8400", "P_LORA_LDO_EN=40", "P_LORA_CTRL=21",
            "SX126X_RXEN=21", "SX126X_DIO2_AS_RF_SWITCH=true",
            "GPS_BAUD_RATE=9600", "PERSISTANT_GPS=1", "ENV_SKIP_GPS_DETECT=1",
        }
        for target in TARGETS:
            with self.subTest(target=target):
                config = self.config["env:T_Beam_1W_SX1262_" + target]
                flags = shlex.split(" ".join(config["build_flags"]))
                defines = {flags[i + 1] for i, flag in enumerate(flags) if flag == "-D"}
                self.assertLessEqual(required, defines)
                self.assertEqual(config["board_build.partitions"], "default_16MB.csv")
                self.assertEqual(config["board_build.variant"], "esp32s3")
                if target == "companion_radio_usb":
                    self.assertIn("ENABLE_USB_INTERFACE", defines)
                if target == "companion_radio_ble":
                    debug = {"BLE_DEBUG_LOGGING", "MESH_PACKET_LOGGING", "MESH_DEBUG", "GPS_NMEA_DEBUG"}
                    self.assertFalse(debug & {flag.split("=")[0] for flag in defines})
        board = json.loads((ROOT / "t-beam-1w.json").read_text())
        self.assertEqual(board["build"]["variant"], "esp32s3")
        self.assertEqual(board["upload"]["flash_size"], "16MB")

    def test_fan_hooks_and_pa_ramp(self):
        for example in ("simple_repeater", "simple_room_server", "companion_radio"):
            source = (ROOT / "examples" / example / "main.cpp").read_text()
            loop = source.split("void loop()", 1)[1]
            self.assertIn(
                "#if defined(TBEAM_1W_SX1262) && defined(P_FAN_CTRL)\n"
                "  update_fan_control();", loop
            )
        board = (ROOT / "src/helpers/esp32/TBeamBoard.h").read_text()
        before_tx = board.split("void onBeforeTransmit()", 1)[1].split("void onAfterTransmit()", 1)[0]
        self.assertNotIn("activate_fan(", before_tx)
        radio = (ROOT / "src/helpers/radiolib/CustomSX1262.h").read_text()
        self.assertIn("int16_t setOutputPower(int8_t power) override", radio)
        self.assertIn("return setPaRampTime(SX126X_PA_RAMP_TIME);", radio)

    def test_actual_fan_control_with_mocked_hardware(self):
        source = (VARIANT / "target.cpp").read_text()
        state = source.split("static bool fanRunning", 1)[1].split("#ifdef DISPLAY_CLASS", 1)[0]
        functions = source.split("void activate_fan()", 1)[1].split("bool radio_init()", 1)[0]
        harness = r"""
#include <cassert>
#include <cstdint>
#define P_FAN_CTRL 41
#define HIGH 1
#define LOW 0
static uint32_t now = 0;
static float temperature = 25;
static int fan = LOW;
static int reads = 0;
uint32_t millis() { return now; }
float temperatureRead() { ++reads; return temperature; }
void digitalWrite(int, int value) { fan = value; }
struct { template<typename... T> void printf(const char*, T...) {} } Serial;
"""
        harness += "static bool fanRunning" + state + "void activate_fan()" + functions
        harness += r"""
int main() {
  now = 999; temperature = 45; update_fan_control();
  assert(reads == 0 && fan == LOW);
  now = 1000; temperature = 44; update_fan_control();
  assert(reads == 1 && fan == LOW);
  now = 2000; temperature = 45; update_fan_control();
  assert(fan == HIGH);
  now = 2500; temperature = 25; update_fan_control();
  assert(reads == 2 && fan == HIGH);
  now = 3000; update_fan_control(); assert(fan == HIGH);
  now = 7000; temperature = 41; update_fan_control(); assert(fan == HIGH);
  now = 8000; temperature = 40; update_fan_control(); assert(fan == LOW);
  now = 9000; temperature = 121; update_fan_control(); assert(fan == LOW);
  now = 10000; temperature = -21; update_fan_control(); assert(fan == LOW);
  now = 11000; temperature = 45; update_fan_control(); assert(fan == HIGH);
  now = 17000; temperature = -21; update_fan_control(); assert(fan == HIGH);
  now = 18000; temperature = 40; update_fan_control(); assert(fan == LOW);
  now = UINT32_MAX - 2000; temperature = 45;
  update_fan_control(); assert(fan == HIGH);
  now = 1000; temperature = 40; update_fan_control(); assert(fan == HIGH);
  now = 3000; update_fan_control(); assert(fan == LOW);
}
"""
        with tempfile.TemporaryDirectory() as directory:
            cpp = Path(directory) / "fan.cpp"
            executable = Path(directory) / "fan"
            cpp.write_text(harness)
            subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            str(cpp), "-o", str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_merge_preserves_tbeam_flash_header_and_returns_errors(self):
        class Environment:
            board = "t_beam_1w"
            commands = []

            def BoardConfig(self):
                return {"build.mcu": "esp32s3", "build.flash_mode": "qio",
                        "upload.flash_size": "16MB"}

            def subst(self, value):
                return self.board

            def Flatten(self, value):
                return value

            def get(self, key, default):
                return ["0x0", "bootloader.bin", "0x8000", "partitions.bin"]

            def Execute(self, command):
                self.commands.append(command)
                return 7

            def AddCustomTarget(self, **kwargs):
                pass

        class Image:
            def get_abspath(self):
                return "firmware.bin"

        env = Environment()
        script = runpy.run_path(str(ROOT / "merge-bin.py"), init_globals={
            "Import": lambda *args: None, "env": env, "projenv": env,
        })
        self.assertEqual(script["merge_bin_action"]([Image()], None, env), 7)
        self.assertNotIn("--flash_mode", env.commands[-1])
        self.assertNotIn("--flash_freq", env.commands[-1])
        self.assertIn("--flash_size 16MB", env.commands[-1])
        env.board = "unrelated_board"
        script["merge_bin_action"]([Image()], None, env)
        self.assertIn("--flash_mode qio", env.commands[-1])
        self.assertIn("--flash_freq", env.commands[-1])


if __name__ == "__main__":
    unittest.main()
