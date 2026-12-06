# Gesture-controlled remote

An EE250 project that uses an ESP32 and an MPU-6050 motion sensor to control browser music playback and an LED on a second ESP32. The Python server recognizes gestures using dynamic time warping (DTW), owns the active mode, and routes actions to the selected output.

```text
Remote ESP32 + IMU -> MQTT -> Python DTW + mode/action logic
                                      |-> Browser music player
                                      |-> MQTT -> Output ESP32 + LED (integration pending)
```

**AI assistance:** This project's code was written with some AI assistance. Acknowledgement is listed in the project files.

## Current status

| Area | Implemented | Remaining |
| --- | --- | --- |
| Motion reception | MQTT validation, connection indicators, raw recording | Verify real ESP32 delivery and timing |
| Dataset tools | Recording-only startup without templates, single-window capture, six-axis plots, accept/discard, performer/session metadata, training/evaluation separation | Collect and review real examples from both performers |
| Recognition | Shared preprocessing, nearest-template DTW, offline replay, live MQTT recognition | Real-data evaluation, uncertainty rejection, stronger repeated-trigger handling |
| Music and modes | Local audio player, manual and live-prediction action paths, Music/Light switching, active-mode display, volume limits, player-state reporting | Verify real gesture-to-audio behavior |
| Lights | Server-side requested on/off and brightness, limits, terminal command previews | Publish MQTT commands and consume confirmed LED state |
| Firmware | Partner branch contains IMU sampling/window publishing, LED PWM/command handling, and reconnection/status code | Build, flash, hardware verification, and reliability fixes |

The reviewed firmware is on `origin/firmware/person-a` at `cb49027`; it has not been merged into this checkout. Its default motion schema matches the server in source review. Remote online-status messages exceed the firmware's current buffer, and the server does not yet subscribe to device status or light state. End-to-end hardware operation is unverified. Temperature control remains an optional, unimplemented feature.

The current local practice training set contains two synthetic `test-remote` examples labeled `increase`. This checks the pipeline only; it cannot demonstrate the other gestures or recognition accuracy. Data files are ignored by Git and must be supplied separately on another machine.

## Controls and responsibilities

| Gesture/action | Music mode | Light mode |
| --- | --- | --- |
| `switch_mode` | Switch to Light | Switch to Music |
| `increase` | Raise volume by 10 percentage points | Raise requested brightness by 10 percentage points |
| `decrease` | Lower volume by 10 percentage points | Lower requested brightness by 10 percentage points |
| `toggle` | Play/pause | Request LED on/off |

Volume and brightness stay within 0–100. The server starts in Music mode with volume and brightness at 50%, playback paused, and the requested light off. Switching mode does not also adjust an output. `idle` and `ordinary_movement` predictions request no action.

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

Other server options are `--mqtt-host` (default `127.0.0.1`), `--mqtt-port` (1883), and `--port` (8000). The dashboard listens on localhost. Press Ctrl+C to stop the server and broker. Restart after Python changes; refresh the browser after web changes. Saving labeled records does not enable recognition or reload templates automatically: restart without `--record-only` to load the current training file. Refreshing clears the selected audio file.

## Music player and dashboard

Select a supported local audio file in **Music Player**. Audio stays in the browser and is not uploaded. Use the built-in player controls or the dashboard's Music-mode Toggle/Increase/Decrease buttons. Selecting another track pauses playback; it does not start the new track automatically.

The dashboard polls server state once per second. Player events report playing, volume, and mute state back to the server; queued updates and stale-response checks help keep the two views synchronized. The music card displays the browser player's actual state. Its Muted label means either explicit mute is enabled or volume is zero; increasing volume restores sound only when explicit mute is disabled.

**Audio status** reports the file or playback error. **Reporting status** reports whether a server update succeeded. A server confirmation does not prove audible playback. No selected file, failed playback, or a decoding error causes a paused-state report. After a playback failure, select another file or press Music-mode Toggle to retry deliberately; automatic playback attempts remain blocked until then.

Built-in player controls can continue working during a server outage, but dashboard buttons and state reporting require the server. Failed reports are not automatically replayed after reconnection, and later polling may reapply old server state. Inspect the player and reporting status before continuing.

Light controls currently change requested software state and print a terminal preview. The displayed light setting is not confirmation of physical LED output. The broker indicator describes the server's broker connection, not either ESP32's availability.

## Recording and labeled datasets

Every valid incoming window is appended to `data/recording.jsonl` with laptop `received_at` time and the original `window`. Raw logging continues independently of labeled capture, including discarded previews. Counts reset on server restart; saved files persist.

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

DTW accumulates squared six-axis sample differences along the best timing alignment, then takes the square root. The nearest template supplies the label; exact ties keep the first template. Smaller distance means a closer match, not a confidence percentage. There is no uncertainty threshold, so unrelated movement can still produce an action.

In normal startup mode, the live server validates, captures/logs, and classifies incoming MQTT windows, then applies the predicted action. With `--record-only`, processing ends after capture/logging and recording-counter updates; prediction and automatic actions are skipped. The dashboard shows recognition as disabled rather than waiting for a prediction. During normal recognition, it shows the label, distance, requested action, and processing status. A one-second cooldown suppresses actions arriving less than one second after the previous processed live action; manual actions bypass it. Adjacent overlapping windows can still trigger twice, and MQTT duplicate windows are not deduplicated.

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

Each actionable prediction waits for Enter before posting to `/api/action`; idle/ordinary predictions do not send. HTTP requests time out after five seconds, stop on failure, and are not automatically retried. Server acceptance confirms the request, not audible playback or LED operation. These replay actions use the manual endpoint and bypass the live cooldown.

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

The partner firmware also defines `ee250/v1/remote/status`, `ee250/v1/light/status`, `ee250/v1/light/cmd`, and `ee250/v1/light/state`. Light commands require version 1, boolean `on`, numeric `brightness`, and optional `seq`. State reports include the applied setting, PWM duty, clamping, and command-sequence echo. Server publishing, subscriptions, and confirmed/pending/disconnected feedback still need integration.

The firmware documentation targets ESP-IDF 5.x; the discovered laptop installation is 6.0.2, so build compatibility is unverified. Firmware source, wiring, and configuration instructions are in `firmware/README.md` on the partner branch; the local `firmware/smoke-test` only provides a heartbeat check.

## Verification and remaining work

Run the existing laptop tests:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_dataset test_live_recognition
```

All 15 passed in the December 5 software review. They cover dataset capture/persistence/validation and live action routing, mode behavior, and cooldown with mocked predictions. They do not establish real DTW accuracy, MQTT delivery from hardware, audible playback, or physical LED operation. Earlier laptop reception, reconnection, invalid-input, and persistence checks were reported passing.

Before declaring the system complete:

- Build/flash both boards; verify stationary sensor readings, real recording, timing, and physical LED output.
- Fix the firmware remote-status buffer and connect server light commands/state plus device-status handling.
- Collect real training and independent evaluation examples from both performers; measure per-gesture accuracy, common confusions, delay, and accidental actions.
- Add/tune uncertainty rejection and handling for overlapping or duplicate windows; verify one action per gesture.
- Test player failures, output limits, power cycles, network recovery, and a complete Music -> Light -> Music demonstration from a fresh start.

## Files and interfaces

| File | Purpose |
| --- | --- |
| `broker.py` | Local MQTT broker |
| `server.py` | HTTP dashboard/API, MQTT reception, live recognition, mode/action state |
| `motion_schema.py` | Shared motion-window validator |
| `dataset.py` | Labeled capture, review, metadata, persistence, quality hints |
| `recognition.py` | Preprocessing, DTW templates, prediction, offline replay |
| `send_test.py` | One synthetic MQTT window |
| `web/` | Current dashboard, music player, dataset plots, styles |
| `test_dataset.py`, `test_live_recognition.py` | Existing laptop tests |
| `firmware/` | Local smoke test; full node projects are on the partner branch |

`GET /api/state` returns application state; `GET /api/dataset` returns capture and dataset state. `POST /api/action` accepts a `gesture` action. Dataset capture/review use `/api/dataset/arm` and `/api/dataset/review`. `POST /api/player-state` accepts a nonempty subset of boolean `playing`, integer `volume` from 0–100, and boolean `muted`; unknown fields/types are rejected with HTTP 400 before any state changes. Successful posts return `{"ok":true}`.

`receiver.py` and `templates/index.html` are the legacy implementation, with a different gesture-message format and an additional Flask dependency not included in the current requirements. Use `server.py` with `web/`; both servers default to port 8000. `PROJECT_DECISIONS.md` preserves historical planning and may describe issues already resolved. `build_schedule_docx.py` is an optional schedule-export helper requiring `python-docx`, not a runtime dependency.

## Troubleshooting

- **Server exits with a training-file error:** normal startup requires valid templates. Use `server.py --record-only` to collect data without them, or fix the training file before enabling recognition.
- **Recordings save but no gestures are predicted:** check whether the server was started with `--record-only`. After collecting valid training records, restart without the flag to enable recognition.
- **Connection refused:** start the broker. For hardware, check laptop IPv4, network access, and private-network firewall rules.
- **Port 8000 occupied:** stop the other server instance, particularly the legacy receiver.
- **Invalid motion window:** compare the payload with `motion_schema.validate_window`; inspect shape, metadata, units, and finite values.
- **Recording fails:** check terminal errors and write access to `data/`.
- **No real data:** manual buttons only test application controls. Watch motion counts, device identity, and saved windows.
- **Music does not play:** choose a supported file and inspect Audio status separately from Reporting status; retry with Music-mode Toggle.
- **Light display changes but LED does not:** the server light path currently produces previews; physical integration remains pending.
