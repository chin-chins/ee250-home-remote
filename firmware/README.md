# Firmware

Two ESP32 nodes. The remote node reads the IMU and publishes motion windows.
The output node drives the LED from commands the Python server sends. Neither
node holds any gesture or mode logic; that all lives on the server.

Written with AI assistance. Every file carries a note saying so.

## Hardware

| Role | Board | Attached part |
| --- | --- | --- |
| Remote node | HiLetgo ESP-WROOM-32 (ESP32-WROOM-32, 38 pin) | HiLetgo GY-521 MPU-6050 |
| Output node | HiLetgo ESP-WROOM-32 (ESP32-WROOM-32, 38 pin) | LED and series resistor |

### Remote node wiring, GY-521 to ESP32

| GY-521 pin | ESP32 pin | Note |
| --- | --- | --- |
| VCC | 3V3 | The breakout has a regulator, but 3V3 keeps the logic levels matched |
| GND | GND | |
| SDA | GPIO 16 | `CONFIG_REMOTE_I2C_SDA_GPIO` |
| SCL | GPIO 17 | `CONFIG_REMOTE_I2C_SCL_GPIO` |
| AD0 | leave unconnected | Floats low, so the address is 0x68 |
| INT | leave unconnected | Sampling is timer driven, not interrupt driven |

### Output node wiring

LED anode to GPIO 18 through a resistor, LED cathode to GND. For a red LED at
roughly 10 mA from the 3.3 V output, 220 ohm is a reasonable choice; 330 ohm is
dimmer and safer on the pin. GPIO 18 avoids the strapping pins, so the board
still enters download mode with the LED attached.

## Building

Builds on ESP-IDF v5.0 through v6.x, which matters because the two releases
differ in ways that break naive code.

The I2C code compiles against the newer `i2c_master` driver on v5.2 and later
and falls back to the legacy `i2c` driver on v5.0 and v5.1. The component
requirements are chosen by major version in each `main/CMakeLists.txt`,
because v6 split LEDC and I2C out of the `driver` umbrella component into
`esp_driver_ledc` and `esp_driver_i2c`. The output node parses its commands
with a small strict reader in `light_cmd.c` rather than cJSON, because v6
dropped the bundled `json` component and depending on a registry download
during a build is a poor trade for a four-field payload.

```
. $HOME/esp/esp-idf/export.sh          # whatever path ESP-IDF lives at
cd firmware/remote-node
idf.py set-target esp32
idf.py menuconfig                      # see settings below
idf.py build flash monitor -p /dev/ttyUSB0
```

Same three commands in `firmware/output-node`. The two boards enumerate as
different serial ports, so check `ls /dev/tty.usbserial-*` on macOS or
`ls /dev/ttyUSB*` on Linux before flashing, and flash them one at a time.

If the build cannot find the shared components, confirm you ran `idf.py` from
inside `remote-node` or `output-node` rather than from `firmware`. Each project
adds `../components` through `EXTRA_COMPONENT_DIRS`.

### Settings that have to be set before first flash

Under `Home remote network` in menuconfig, on both boards:

- `APP_WIFI_SSID` and `APP_WIFI_PASSWORD`
- `APP_MQTT_URI`, which is the laptop's address on the Wi-Fi network, for
  example `mqtt://192.168.1.42:1883`. Not `127.0.0.1`, which on the ESP32
  means the ESP32 itself.

Credentials land in `sdkconfig`, which `.gitignore` already excludes.

Under `Remote node`, the sampling defaults are 50 Hz, 100-sample windows and a
50-sample hop. Under `Output node`, the LED pin, PWM frequency, brightness
limits and gamma are adjustable, and the temperature feature is off.

## MQTT topics

`ee250/v1/remote/motion` already matches `validate_window` in `server.py`. The
other three topics are new and need Person B to match them.

| Topic | Direction | QoS | Retained |
| --- | --- | --- | --- |
| `ee250/v1/remote/motion` | remote to server | 1 | no |
| `ee250/v1/remote/status` | remote to server | 1 | yes |
| `ee250/v1/light/cmd` | server to output node | 1 | no |
| `ee250/v1/light/state` | output node to server | 1 | yes |
| `ee250/v1/light/status` | output node to server | 1 | yes |

### Motion window

Unchanged from the agreed schema. `t0_ms` is milliseconds since that board
booted, not wall clock time, because the nodes have no clock source. Pair it
with `boot_id` to order samples within a run, and use the server's own
`received_at` for anything that needs real time.

Windows overlap by default. With a 100-sample window and a 50-sample hop, a
window arrives every second and each sample appears in two of them, so the
recognizer gets a decision every second instead of every two. Setting
`REMOTE_WINDOW_HOP_SAMPLES` to 100 turns overlap off, which is the cleaner
setting while recording labeled training data.

### Light command, server to output node

```json
{"schema_version": 1, "on": true, "brightness": 70, "seq": 12}
```

`on` must be a boolean and `brightness` a number. `seq` is optional and is
echoed back so the server can match a command to its result. Anything else is
rejected and counted. Brightness outside the configured limits is clamped
rather than dropped, and the state message says so.

### Light state, output node to server

```json
{"schema_version": 1, "device_id": "light-a1b2c3", "boot_id": "...",
 "on": true, "brightness": 70, "requested_brightness": 70, "clamped": false,
 "duty": 3449, "duty_max": 8191, "cmd_seq": 12, "applied_ms": 148293}
```

Retained, and republished on every reconnect, so a dashboard that starts late
still shows the real state of the light. `brightness` is what the LED is
actually doing; `requested_brightness` is what was asked for.

### Status

Both nodes publish status on their own topic every five seconds, retained,
with a retained last will carrying `"online": false`. A node that loses power
therefore shows as offline on the dashboard without the server needing a
timeout of its own.

Shared fields are `online`, `device_id`, `boot_id`, `ip`, `rssi_dbm`,
`uptime_s` and `free_heap`. The remote node adds `imu_ready`, `windows_published`,
`windows_dropped_queue`, `windows_dropped_offline`, `imu_errors` and
`late_samples`. The output node adds `commands_applied`, `commands_rejected`,
`commands_clamped` and `brightness_limits`.

Those counters are the first place to look when recognition degrades. Rising
`late_samples` means the sampling cadence is slipping; rising
`windows_dropped_queue` means publishing is slower than the hop.

## Layout

```
firmware/
  components/
    app_json/      number and string formatting into a fixed buffer
    app_net/       Wi-Fi station, MQTT session, last will, status task
  remote-node/     IMU sampling, windowing, motion publishing
  output-node/     LED PWM, command handling, state reporting
  tools/           host test for the window serializer
  smoke-test/      day-one build and serial check, no wiring needed
```

The two shared components exist because both nodes need identical Wi-Fi and
MQTT behavior, and duplicating that is how the two boards end up reconnecting
differently under pressure.

## Checking the wire format without hardware

`tools/` compiles the real firmware sources with a host compiler and checks
both directions of the wire format, so a mismatch fails here rather than
during a demo.

The outbound direction runs the serializer's output through `validate_window`
imported from `motion_schema.py`, the same function the server rejects windows
with. The inbound direction feeds the command reader the exact payload
`server.py` published during a live broker run, plus the malformed and
hostile cases it has to refuse.

```
cd firmware/tools
make check
```

It needs `cc`, `python3` and the repo's Python requirements installed, and no
ESP-IDF toolchain. Both suites must print a passing line.

## Bring-up order

1. Flash `smoke-test` to each board and confirm the heartbeat on the serial
   monitor. This separates toolchain problems from wiring problems.
2. Flash `remote-node`. Hold the board still for the first half second after
   reset. The log reports the stationary accelerometer and gyroscope averages
   and fails loudly if the magnitude is not near 9.8, which is what a swapped
   or missing connection looks like.
3. Start `broker.py` and `server.py` on the laptop, then watch
   `motion_windows` climb on the dashboard.
4. Flash `output-node` and publish a light command by hand to confirm the LED
   responds before involving gesture recognition.

```
mosquitto_pub -h 127.0.0.1 -t ee250/v1/light/cmd -q 1 \
  -m '{"schema_version":1,"on":true,"brightness":70,"seq":1}'
```

Without `mosquitto_pub` installed, the same thing from Python:

```
python3 -c "from paho.mqtt.publish import single; single('ee250/v1/light/cmd', '{\"schema_version\":1,\"on\":true,\"brightness\":70,\"seq\":1}', hostname='127.0.0.1', qos=1)"
```

## Known constraints

The broker in `broker.py` binds to `127.0.0.1`, which accepts connections only
from the laptop itself. The ESP32s cannot reach it until that bind address
becomes `0.0.0.0`, and the laptop firewall has to allow inbound port 1883.

Each window is roughly 4.5 to 6.5 kB of JSON. At the default hop that is about
6 kB per second over Wi-Fi, which is comfortable, but it is why
`APP_MQTT_OUT_BUFFER` defaults to 10 kB and why the publisher runs on its own
task.

Wi-Fi power save is disabled. Leaving it on adds tens of milliseconds of
latency per publish, which shows up directly in gesture-to-action delay.
