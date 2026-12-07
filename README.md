# Gesture-controlled remote

**Team:** Reyna Patel and Chimdinma Nwamgbe

An EE250 project that uses an ESP32 and an MPU-6050 motion sensor to control browser music playback and an LED on a second ESP32. The Python server recognizes gestures using dynamic time warping (DTW), owns the active mode, and routes actions to the selected output.

```text
Remote ESP32 + IMU -> MQTT -> Python DTW + mode/action logic
                                      |-> Browser music player
                                      |-> MQTT -> Output ESP32 + LED
```

**AI assistance:** This project's code was written with some AI assistance. Acknowledgement is listed in the project files.

## Current status

| Area | Implemented | Remaining |
| --- | --- | --- |
| Motion reception | MQTT validation, connection indicators, raw recording | Verify real ESP32 delivery and timing |
| Dataset tools | Recording-only startup without templates, single-window capture, six-axis plots, accept/discard, performer/session metadata, training/evaluation separation | Collect and review real examples from both performers |
| Recognition | Shared preprocessing, nearest-template DTW, offline/live recognition, optional distance rejection, duplicate suppression, idle-rearmed gesture gate plus cooldown | Calibrate rejection and validate idle recognition/one action per gesture with real data |
| Music and modes | Local audio player, manual and live-prediction action paths, Music/Light switching, active-mode display, volume limits, player-state reporting | Verify real gesture-to-audio behavior |
| Lights | MQTT commands, matching output-state confirmation, separate requested/reported settings, device status, timeout/disconnection feedback | Verify physical LED operation with the boards |
| Firmware | Partner firmware merged into the integration branch; source unchanged by Python integration | Build, flash, hardware verification, and reliability fixes |

The reviewed firmware from `origin/firmware/person-a` at `cb49027` is now merged into this integration checkout. Its default motion schema matches the server in source review. Remote online-status messages exceed the firmware's current buffer; the firmware remains unchanged and that issue still needs coordination with Person A. The server now subscribes to both device-status topics and light state. End-to-end hardware operation is unverified. Temperature control remains an optional, unimplemented feature.

As of the December 5 documentation review, the local practice training set contains four synthetic `test-remote` examples, all labeled `increase`, and no evaluation file. This checks the pipeline only; it cannot demonstrate the other gestures, idle rearming, or recognition accuracy. Data files are ignored by Git and must be supplied separately on another machine.

Manual simulator and browser music-playback checks were reported successful on December 5. Automated software checks pass as described below. These results do not establish that the ESP32 firmware, real gestures, or physical LED work end to end.

## Controls and responsibilities

| Gesture/action | Music mode | Light mode |
| --- | --- | --- |
| `switch_mode` | Switch to Light | Switch to Music |
| `increase` | Raise volume by 10 percentage points | Raise requested brightness by 10 percentage points |
| `decrease` | Lower volume by 10 percentage points | Lower requested brightness by 10 percentage points |
| `toggle` | Play/pause | Request LED on/off |

Volume and brightness stay within 0–100. The server starts in Music mode with volume and brightness at 50%, playback paused, and the requested light off. Switching mode does not also adjust an output. `idle`, `ordinary_movement`, and rejected `unknown` predictions request no action. Live gesture actions require the gesture gate and cooldown to permit execution; manual dashboard buttons bypass both.

Person A develops the C/ESP-IDF firmware, IMU sampling, MQTT communication, and LED control. Person B develops the Python server, recording tools, DTW recognition, browser music player, dashboard, and software tests. Both handle integration, real-data collection, evaluation, and the demonstration.

## Setup and startup on Windows

Run commands in PowerShell from the project folder. The current development environment uses Python 3.14.2. Create an environment if needed and install the runtime dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Dependencies are `paho-mqtt` 2.1.0 for MQTT and `amqtt` 0.11.3 for the local broker. DTW uses Python's standard library. A browser with local audio-file support is required for playback; ESP-IDF is required separately for firmware builds.

**Choose a startup mode:** Use `--record-only` to open the dashboard and collect data without training templates. It skips training-file loading and disables live gesture recognition and automatic motion-triggered actions, even if a training file already exists. Validation, raw logging, labeled capture/review, and manual dashboard/music controls remain available. Normal startup without the flag loads `data/dataset/train.jsonl` and requires at least one valid training record; missing, invalid, or empty training data stops that startup. Keep synthetic practice recordings separate from the final real dataset.

Start the broker in terminal 1:

```powershell
.\.venv\Scripts\python.exe broker.py
```

Start the server in terminal 2 for data collection:

```powershell
.\.venv\Scripts\python.exe server.py --record-only
```

To enable live recognition once valid training recordings are available, stop the server and restart without the flag:

```powershell
.\.venv\Scripts\python.exe server.py
```

Open [the dashboard](http://127.0.0.1:8000) and confirm the broker shows Connected. In terminal 3, send one synthetic two-second motion window:

```powershell
.\.venv\Scripts\python.exe send_test.py
```

Motion windows and saved counts should each increase by one, the device should be `test-remote`, and recording should show Saved successfully. In recording-only mode, the footer identifies recognition as disabled and incoming motion does not trigger actions. In normal mode, this also invokes live recognition and can change application state; a synthetic prediction is not a real gesture result. The publisher sends all 100 samples in one message and does not read hardware.

Other server options are `--mqtt-host` (default `127.0.0.1`), `--mqtt-port` (1883), `--port` (8000), and `--max-distance` (optional finite, nonnegative DTW rejection limit; disabled when omitted). Calibrate the limit with development recordings before using it in the demo; no calibrated value is established yet. The dashboard listens on localhost. Press Ctrl+C to stop the server and broker. Restart after Python changes; refresh the browser after web changes. Saving labeled records does not enable recognition or reload templates automatically: restart without `--record-only` to load the current training file. Refreshing clears the selected audio file.

## Music player and dashboard

Select a supported local audio file in **Music Player**. Audio stays in the browser and is not uploaded. Use the built-in player controls or the dashboard's Music-mode Toggle/Increase/Decrease buttons. Selecting another track pauses playback; it does not start the new track automatically.

The dashboard polls server state once per second. Player events report playing, volume, and mute state back to the server; queued updates and stale-response checks help keep the two views synchronized. The music card displays the browser player's actual state. Its Muted label means either explicit mute is enabled or volume is zero; increasing volume restores sound only when explicit mute is disabled.

**Audio status** reports the file or playback error. **Reporting status** reports whether a server update succeeded. A server confirmation does not prove audible playback. No selected file, failed playback, or a decoding error causes a paused-state report. After a playback failure, select another file or press Music-mode Toggle to retry deliberately; automatic playback attempts remain blocked until then.

Built-in player controls can continue working during a server outage, but dashboard buttons and state reporting require the server. Failed reports are not automatically replayed after reconnection, and later polling may reapply old server state. Inspect the player and reporting status before continuing.

Light controls change the requested setting and publish to the output node when its status is fresh and online. The dashboard separately shows the last reported output, pending/confirmed/failed commands, and each device's availability. A device confirmation reports firmware-applied state; inspect the LED to verify physical operation. The broker indicator describes only the server's broker connection.

## Test integration without the boards

Use three PowerShell terminals in the project folder:

```powershell
# Terminal 1: broker
.\.venv\Scripts\python.exe broker.py
```

```powershell
# Terminal 2: server; no training data required
.\.venv\Scripts\python.exe server.py --record-only
```

```powershell
# Terminal 3: simulated output node
.\.venv\Scripts\python.exe simulate_light.py
```

Open [the dashboard](http://127.0.0.1:8000). Within five seconds, Light node should show Online. Click Switch mode to select Light, then Toggle and Increase/Decrease. Requested and last-reported values should agree and the command should show Confirmed by output node. The reported device is `simulated-light`; this checks Python/MQTT integration, not the C firmware or physical LED. Remote status remains Unknown without a remote publishing status.

Stop the simulator with Ctrl+C. Light node should show Offline. Further light actions update the requested display but report Not sent, leaving the last reported setting unchanged. Restarting the simulator does not replay those actions; send a new action deliberately. Stop the simulator before connecting the real output node because both subscribe to the same command topic.

Commands include `schema_version`, `on`, integer `brightness`, and a unique `seq`. They use non-retained QoS 0 to avoid queued QoS 1 replay on reconnection. A live state report must echo that sequence and the target device/boot IDs to confirm the command. Only the latest pending command is tracked; confirmation times out after five seconds. Stored/retained reports never confirm a new command or establish current availability. Fresh online status is required before sending; availability becomes Unknown after 20 seconds without a fresh heartbeat (firmware default: every five seconds). Increase that freshness interval if the firmware's status period is configured longer. Requests are never retried automatically.

The server does not overwrite your requested settings with retained or unsolicited output state. After a restart, compare requested and reported settings before using relative controls. A confirmed setting that differs from the request is reported explicitly, such as when firmware brightness limits clamp a request.

## Recording and labeled datasets

Every valid incoming motion window not suppressed as a remembered duplicate is appended to `data/recording.jsonl` with laptop `received_at` time and the original `window`. Raw logging continues independently of labeled capture, including discarded previews. Duplicate messages do not fill an armed capture or add another raw record. Windows blocked later by the gesture gate or cooldown still get recorded and classified. Counts reset on server restart; saved files persist.

To create labeled records:

1. Enter performer and session IDs using letters, numbers, underscores, or hyphens. Choose Training or Evaluation and one of `switch_mode`, `increase`, `decrease`, `toggle`, `idle`, or `ordinary_movement`.
2. Click **Capture next window** and perform a gesture inside the next complete two-second window. Capture has no remote start trigger; coordinate timing with the sender.
3. Inspect the six plots, metadata, and quality hints. **Accept labeled window** saves it; **Discard window** allows another attempt. Each capture is explicitly armed once.
4. Collect every label from both performers, including idle and ordinary movement. Use independent sessions for evaluation; keep evaluation data out of template building and tuning.

Accepted records go to `data/dataset/train.jsonl` or `evaluation.jsonl` and include record/performer/session IDs, label, split, reception time, original window, and quality hints. `sessions.json` locks each session to one performer and one split across restarts. Use a new session ID to change either. The selector displays the latest 30 accepted records; older records remain on disk.

Armed captures and unaccepted previews are lost on restart. Accepted records persist. Do not treat the raw log or synthetic practice captures as a ready-made real training/evaluation dataset. Quality hints identify all-zero or nearly constant windows; inspect clipping, alignment, and consistency manually. Flat individual axes can be normal.

The firmware defaults to 50% overlap: 100-sample windows with a 50-sample hop. For labeled collection, set its hop to 100 to avoid sharing samples between adjacent windows. Check actual signal alignment before collecting a large batch.

## Gesture recognition and replay

Training and live windows use the same preprocessing in axis order `ax, ay, az, gx, gy, gz`: divide acceleration by 9.81 and gyro values by 1.0. All 100 samples, gravity, orientation, and raw recordings are preserved. Each accepted training record becomes a template.

DTW accumulates squared six-axis sample differences along the best timing alignment, then takes the square root. The nearest template supplies the label; exact ties keep the first template. Smaller distance means a closer match, not a confidence percentage. Both `server.py` and `recognition.py` accept `--max-distance`: a nearest-template distance strictly above the supplied limit produces `unknown` and no action; equality is accepted. Omitting the option disables rejection. The nearest-match distance and template identifier remain available for diagnostics. Select the limit using training/development recordings, then assess it on untouched evaluation recordings.

In normal startup mode, the live server validates, captures/logs, and classifies incoming MQTT windows, then checks the gesture gate and cooldown before applying an action. With `--record-only`, processing ends after capture/logging and recording-counter updates; prediction and automatic actions are skipped. The dashboard shows recognition as disabled rather than waiting for a prediction. During normal recognition, it shows the label, distance, requested action, and processing status. A requested action shown in the prediction footer does not mean it executed; inspect its status and, for lights, the separate output-node confirmation.

### Duplicate suppression and gesture gate

The server remembers the latest 512 successfully recorded `(device_id, boot_id, seq)` identities and suppresses repeat messages before capture, logging, and recognition. This history is bounded and resets on server restart; it is not persistent deduplication. Device-status and light-state messages take a separate route and do not enter recognition.

Each `(device_id, boot_id)` has a gate containing `armed`, `idle_count`, and `last_seq`. A newly encountered pair starts armed. For live predictions:

1. A sequence number less than or equal to the gate's last examined sequence returns `out_of_order` without changing the gate. Previously unseen older windows may still be recorded/classified before this check.
2. A sequence gap resets the idle streak before considering the current prediction; a current idle prediction then starts a new streak at one.
3. Two consecutive `idle` predictions rearm the gate (`IDLE_WINDOWS_TO_REARM = 2`). Idle itself never acts. Any non-idle prediction resets the streak; `unknown` and `ordinary_movement` do not rearm it.
4. An actionable prediction while disarmed returns `gesture_active`, even if its label differs from the previous gesture. The window is still recorded and classified.
5. An armed actionable prediction must also pass the one-second server-wide cooldown (`COOLDOWN_SECONDS = 1.0`). An interval below one second returns `cooldown`; exactly one second is allowed. Cooldown suppression leaves the gate armed and preserves the previous action timestamp.
6. After the server processes the action, it disarms that gate and updates the last-action time. This also applies to a light request whose MQTT delivery later fails or remains unconfirmed: gate processing is separate from physical-output success.

Example: `increase -> increase -> idle -> idle -> increase` produces two increases if the second deliberate gesture also passes cooldown. This requires reliable idle recognition and a pause between gestures; it does not establish one action per physical gesture until tested with real data. With the current increase-only synthetic templates, the recognizer cannot predict idle to rearm. A new boot ID receives a separate fresh gate, and restarting the server clears all gate memory; broker reconnection alone does not rearm it.

| Dashboard recognition status | Meaning |
| --- | --- |
| `processed` | Server applied the mode/music action or processed a light request; inspect light feedback separately |
| `gesture_active` | Gate is waiting for two consecutive idle predictions |
| `cooldown` | Armed prediction arrived too soon after the previous processed live action |
| `no_action` | Idle or ordinary movement; no output requested |
| `rejected` | Nearest DTW distance exceeded the configured limit |
| `out_of_order` | Sequence was not newer than this gate's last examined window |

Manual dashboard actions and replay actions sent through `/api/action` bypass the live gate and cooldown and do not rearm or disarm the gate. The simulator sends light feedback only; it does not generate motion or test idle recognition.

Offline preview changes no outputs and needs no running broker, server, or browser. For a training-data pipeline check:

```powershell
.\.venv\Scripts\python.exe recognition.py --replay data/dataset/train.jsonl --replay-split train
```

For independent evaluation:

```powershell
.\.venv\Scripts\python.exe recognition.py --train data/dataset/train.jsonl --replay data/dataset/evaluation.jsonl --replay-split evaluation
```

Evaluation rejects record IDs or sessions shared with training. Renaming copied recordings does not make them independent. Output includes expected/predicted labels, DTW distance, matching template, action, and aggregate matches. Training self-matches measure pipeline consistency, not accuracy. Use repeatable `--exclude-session SESSION_ID` options to omit practice sessions from both inputs; live startup does not apply these exclusions.

To deliberately send replay predictions to the running server, add `--send-actions`:

```powershell
.\.venv\Scripts\python.exe recognition.py --replay data/dataset/train.jsonl --replay-split train --send-actions
```

Each actionable prediction waits for Enter before posting to `/api/action`; idle, ordinary, and rejected predictions do not send. HTTP requests time out after five seconds, stop on failure, and are not automatically retried. Server acceptance confirms the request, not audible playback or LED operation. These replay actions use the manual endpoint and bypass the live gate and cooldown. Offline replay measures window classification, not the live gate's handling of a continuous stream. Supply the same calibrated `--max-distance` to replay and live startup when comparing their classification behavior.

## Motion format and ESP32 integration

The server accepts motion on `ee250/v1/remote/motion` with QoS 1:

| Field | Required value |
| --- | --- |
| `schema_version` | Integer `1` |
| `device_id`, `boot_id` | Nonempty strings, at most 64 characters each |
| `seq`, `t0_ms` | Nonnegative integers |
| `sample_rate_hz` | `50` |
| `units` | `{"accel":"m/s^2","gyro":"rad/s"}` |
| `samples` | Exactly 100 rows of six finite numbers: ax, ay, az, gx, gy, gz |

Firmware `t0_ms` is milliseconds since board boot; use `boot_id` to distinguish runs and laptop reception time for wall-clock records. The synthetic publisher instead uses an epoch-based timestamp. Neither field alone establishes actual sampling precision.

For hardware testing, use the sensor-publishing firmware, put both ESP32s and the laptop on the same network, and give the firmware the laptop's active Wi-Fi IPv4 address from `ipconfig`: `mqtt://LAPTOP_IPV4:1883`. `127.0.0.1` on a board refers to that board. The broker already binds to `0.0.0.0:1883`; allow inbound TCP 1883 on the private network if needed. It allows anonymous connections and is intended for the trusted project network. Stop the simulated publisher and confirm the real `remote-...` device appears.

The firmware defines `ee250/v1/remote/status`, `ee250/v1/light/status`, `ee250/v1/light/cmd`, and `ee250/v1/light/state`. Light commands require version 1, boolean `on`, numeric `brightness`, and optional `seq`. State reports include the applied setting, PWM duty, clamping, and command-sequence echo. These topics are now connected through `hardware_bridge.py` for both manual and recognized actions. Status/state messages are validated and routed separately from motion recording and recognition.

The firmware documentation targets ESP-IDF 5.x; the discovered laptop installation is 6.0.2, so build compatibility is unverified. Firmware source, wiring, and configuration instructions are now available in `firmware/README.md` in this integration checkout.

## Verification and remaining work

Run the existing laptop tests:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_dataset test_live_recognition test_duplicate_windows test_recognition test_hardware_bridge test_mqtt_integration
```

All 51 tests passed in the December 5 software check. They cover dataset capture/persistence/validation, live action routing, modes, duplicate suppression, optional rejection thresholds, firmware message compatibility, and command confirmation/failure handling. Gate tests cover repeated actionable predictions, two-idle rearming, interrupted idle streaks, sequence gaps, older/equal sequence rejection, and cooldown behavior including its exact boundary. The integration test starts an isolated local broker, a recording-only server, and the simulated output node, then checks dashboard-to-MQTT confirmation and offline handling. Mocked predictions establish control-flow behavior, not real gesture accuracy. These tests do not establish MQTT delivery from hardware, audible playback, or physical LED operation.

For a focused check while editing gate behavior:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_live_recognition
```

Before declaring the system complete:

- Build/flash both boards; verify stationary sensor readings, real recording, timing, and physical LED output.
- Coordinate the firmware remote-status buffer fix with Person A; verify light commands/state and device-status handling on hardware.
- Collect real training and independent evaluation examples from both performers; measure per-gesture accuracy, common confusions, delay, and accidental actions.
- Calibrate the implemented distance rejection and validate the idle-rearmed gate with real overlapping windows; measure missed/double actions and the pause needed between deliberate gestures.
- Test player failures, output limits, power cycles, network recovery, and a complete Music -> Light -> Music demonstration from a fresh start.

## Files and interfaces

| File | Purpose |
| --- | --- |
| `broker.py` | Local MQTT broker |
| `server.py` | HTTP dashboard/API, MQTT routing/recording, duplicate suppression, live recognition, per-device/boot gate, cooldown, shared mode/action path |
| `hardware_bridge.py` | Firmware status validation, light command publishing, confirmation/timeout tracking |
| `simulate_light.py` | Explicitly simulated MQTT output node for laptop-only integration checks |
| `motion_schema.py` | Shared motion-window validator |
| `dataset.py` | Labeled capture, review, metadata, persistence, quality hints |
| `recognition.py` | Preprocessing, DTW templates, optional distance rejection, offline replay/evaluation |
| `send_test.py` | One synthetic MQTT window |
| `web/index.html`, `web/main.js` | Dashboard/music controls, requested and reported light settings, device availability, recognition status |
| `web/dataset.js`, `web/style.css` | Dataset capture/review plots and dashboard styling |
| `test_dataset.py` | Dataset capture, persistence, validation, and dashboard/API checks |
| `test_live_recognition.py` | Live actions/modes, repeat suppression, idle rearming, cooldown, idle interruptions, sequence gaps and ordering |
| `test_duplicate_windows.py` | Bounded duplicate history and duplicate suppression before recording/capture/recognition |
| `test_recognition.py` | Distance rejection, replay diagnostics, configuration, and rejected-action handling |
| `test_hardware_bridge.py` | Firmware messages, command publishing, confirmation matching, availability, and failures |
| `test_mqtt_integration.py` | Isolated local broker/server/simulated-light integration test |
| `firmware/` | Merged remote/output node firmware plus local hardware experiments |
| `firmware-review.md` | Earlier source-review findings and hardware checklist; progress statements may predate integration |
| `two-week-build-schedule.md` | November 24–December 7 plan; unchecked boxes are not an automatically maintained progress report |

`GET /api/state` returns application state, including `last_recognition`, `remote_status`, `light_node_status`, `light_status`, and `light_reported`; `GET /api/dataset` returns capture and dataset state. `POST /api/action` accepts a manual `gesture` action and bypasses the live gate/cooldown. Dataset capture/review use `/api/dataset/arm` and `/api/dataset/review`. `POST /api/player-state` accepts a nonempty subset of boolean `playing`, integer `volume` from 0–100, and boolean `muted`; unknown fields/types are rejected with HTTP 400 before any state changes. Successful posts return `{"ok":true}`; this does not confirm light delivery.

### Recent changes — December 5

- Added `hardware_bridge.py`, `simulate_light.py`, `test_hardware_bridge.py`, and `test_mqtt_integration.py` for firmware-compatible Python messaging, explicit simulated output, and confirmation/failure checks.
- Updated `server.py` to route device/status messages separately, connect manual and live light requests to MQTT, deduplicate motion windows, and run `get_gesture_gate()` / `evaluate_gesture_gate()` before the existing cooldown.
- Updated `recognition.py` and its tests with optional `--max-distance` rejection shared by live recognition and offline replay.
- Updated `web/index.html` and `web/main.js` with device availability and separate requested/reported light output. Existing recognition status display also shows gate decisions.
- Expanded `test_live_recognition.py` with repeated-gesture, idle rearming, cooldown, interrupted-idle, gap, and ordering checks. `test_duplicate_windows.py` covers MQTT duplicate handling separately.
- Updated this README to reflect current startup, integration, recognition behavior, test coverage, and hardware/data limitations. The Python integration and gate work did not modify the partner's firmware source.

`receiver.py` and `templates/index.html` are the legacy implementation, with a different gesture-message format and an additional Flask dependency not included in the current requirements. Use `server.py` with `web/`; both servers default to port 8000. `PROJECT_DECISIONS.md` preserves historical planning and may describe issues already resolved. `build_schedule_docx.py` is an optional schedule-export helper requiring `python-docx`, not a runtime dependency.

## Troubleshooting

- **Server exits with a training-file error:** normal startup requires valid templates. Use `server.py --record-only` to collect data without them, or fix the training file before enabling recognition.
- **Recordings save but no gestures are predicted:** check whether the server was started with `--record-only`. After collecting valid training records, restart without the flag to enable recognition.
- **Only the first live gesture acts:** inspect the footer for `gesture_active`. Allow two consecutive idle predictions before the next gesture; unknown/ordinary predictions do not rearm. Include real idle templates in training. The current increase-only practice dataset cannot rearm through idle recognition.
- **Gesture status is processed but the light did not change:** processed means the server handled the request. Inspect `light_status`, node availability, and last reported output for actual device confirmation; failed delivery does not automatically rearm or retry the gesture.
- **Window is out_of_order:** inspect `seq` within the same device/boot pair. Use increasing sequence numbers, and change `boot_id` when the board restarts its sequence. A gap breaks the idle streak; an older window cannot change the gate.
- **Connection refused:** start the broker. For hardware, check laptop IPv4, network access, and private-network firewall rules.
- **Port 8000 occupied:** stop the other server instance, particularly the legacy receiver.
- **Invalid motion window:** compare the payload with `motion_schema.validate_window`; inspect shape, metadata, units, and finite values.
- **Recording fails:** check terminal errors and write access to `data/`.
- **No real data:** manual buttons only test application controls. Watch motion counts, device identity, and saved windows.
- **Music does not play:** choose a supported file and inspect Audio status separately from Reporting status; retry with Music-mode Toggle.
- **Requested light display changes but output does not:** inspect command status and Light node availability. The node needs fresh online status; a stored state is not proof of connectivity. Confirm both boards use the laptop broker address, stop the simulator, and compare the last reported output with the physical LED.
