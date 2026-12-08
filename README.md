# Gesture-Controlled Home Remote

**Team:** Reyna Patel and Chimdinma Nwamgbe

An EE250 project that turns hand motion into music and lighting controls. An ESP32 with an MPU-6050 captures accelerometer and gyroscope readings and sends them over MQTT to a Python server. The server recognizes gestures using dynamic time warping (DTW), manages the active mode, and routes actions to a browser music player or an LED connected to a second ESP32.

The dashboard brings together playback, lighting, device status, gesture recognition, and labeled data collection.

```text
Remote ESP32 + MPU-6050
          |
          | Motion windows over MQTT
          v
     MQTT broker <----------> Python server + DTW
          |                              |
          | Light commands               | HTTP / dashboard state
          v                              v
  Output ESP32 + LED              Browser dashboard + music player
          |
          +---- State and status over MQTT ----> Python server
```

## Features

- Music and Light modes with shared gesture and manual controls.
- Six-axis DTW recognition with optional distance rejection.
- Duplicate suppression, idle-based rearming, and a live action cooldown.
- Local audio playback with synchronized volume and playback state.
- Separate requested and reported light settings, command confirmation, and device availability.
- Labeled capture with six-axis plots, review, performer/session metadata, and separate training and evaluation datasets.
- Offline replay, an MQTT light simulator, and automated software tests.

The repository includes the application and both firmware projects. Real-device operation and recognition accuracy require hardware validation; no measured accuracy is claimed here.

## Controls

| Recognized action | Music mode | Light mode |
| --- | --- | --- |
| `switch_mode` | Switch to Light | Switch to Music |
| `increase` | Raise volume by 10 percentage points | Raise requested brightness by 10 percentage points |
| `decrease` | Lower volume by 10 percentage points | Lower requested brightness by 10 percentage points |
| `toggle` | Play or pause | Request LED on or off |

Volume and requested brightness stay within 0–100%. The server starts in Music mode with volume and brightness at 50%, playback paused, and the requested light off. Switching modes does not also change an output. `idle`, `ordinary_movement`, and rejected `unknown` predictions perform no action.

Manual dashboard actions bypass the live gesture gate and cooldown.

## Quick start

### Requirements

- Python compatible with [requirements.txt](requirements.txt). The development environment uses Python 3.14.2.
- A browser that supports local audio playback.
- For hardware: two ESP32 boards, an MPU-6050, an LED with a series resistor, and ESP-IDF. See the [firmware guide](firmware/README.md) for wiring and configuration.

Runtime dependencies are `paho-mqtt==2.1.0` and `amqtt==0.11.3`. DTW uses the Python standard library.

### Install

Run these commands in PowerShell from the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

On macOS or Linux, create the environment with `python3 -m venv .venv` and use `.venv/bin/python` in place of `.\.venv\Scripts\python.exe` below.

### Start the broker and dashboard

In terminal 1:

```powershell
.\.venv\Scripts\python.exe broker.py
```

In terminal 2:

```powershell
.\.venv\Scripts\python.exe server.py --record-only
```

Open the [dashboard](http://127.0.0.1:8000). Recording-only mode works without a training dataset. Motion validation, raw recording, labeled capture, and manual controls remain available; recognition and automatic gesture actions are disabled.

To check motion reception without a board, run this in terminal 3:

```powershell
.\.venv\Scripts\python.exe send_test.py
```

The publisher sends one synthetic two-second window as `test-remote`. The dashboard's motion and saved-window counts should each increase by one. This checks reception and recording, not recognition accuracy. Stop each process with Ctrl+C.

### Enable live recognition

After collecting valid training records in `data/dataset/train.jsonl`, restart the server without `--record-only`:

```powershell
.\.venv\Scripts\python.exe server.py
```

Normal startup requires a valid, nonempty training file. Templates load at startup, so restart after changing training data. Recordings are ignored by Git and must be collected or supplied separately on a new machine.

| Server option | Default | Purpose |
| --- | --- | --- |
| `--record-only` | Off | Collect data without loading templates or recognizing gestures |
| `--mqtt-host` | `127.0.0.1` | Broker address |
| `--mqtt-port` | `1883` | Broker port |
| `--port` | `8000` | Local dashboard port |
| `--max-distance` | Disabled | Reject matches above a finite, nonnegative DTW distance |

Choose a distance threshold using development recordings before evaluating on independent data. No calibrated threshold is established.

## Using the dashboard

### Music

Choose a supported local audio file in the music card, then use Play / pause and the volume controls. Audio stays in the browser and is not uploaded. Selecting a new file pauses playback; refreshing clears the selection.

The browser reports playback, volume, and mute state to the server. **Audio status** describes playback or file errors; **Reporting status** describes communication with the server. After a playback failure, select another file or press Play / pause to retry. Increasing volume does not clear explicit mute in the browser player.

### Lights and device status

Switch to Light mode to toggle the output and adjust brightness. The dashboard shows the requested setting separately from the last setting reported by the output node. Confirmation requires a matching live report from that node.

Light commands require fresh online status and are not automatically retried or replayed after reconnection. Once a disconnected node returns, deliberately issue a new action. Confirmation reports firmware-applied state; inspect the LED to check physical operation.

The broker indicator describes the server's MQTT connection. Remote and Light node indicators describe the devices. Retained messages alone do not establish current availability.

### Try the light simulator

With the broker and recording-only server running, start:

```powershell
.\.venv\Scripts\python.exe simulate_light.py
```

The Light node should appear online as `simulated-light`. Switch to Light mode and try Toggle and Increase/Decrease. The reported setting should follow the request and show confirmation. Stop the simulator to check offline feedback.

Stop the simulator before connecting the real output node because both listen on the same command topic. The simulator checks Python/MQTT behavior, not ESP32 firmware or a physical LED.

## Recording a dataset

1. Start the server with `--record-only` and connect the remote node.
2. Enter performer and session IDs using letters, numbers, underscores, or hyphens.
3. Choose Training or Evaluation and a label: `switch_mode`, `increase`, `decrease`, `toggle`, `idle`, or `ordinary_movement`.
4. Click **Capture next window** and perform the gesture during the next complete two-second window. Capture does not trigger sampling on the remote.
5. Review the six-axis plots and quality hints, then accept or discard the window. Arm a new capture for each example.

Collect every label from both performers, including idle and ordinary movement. Use independent sessions for evaluation, and keep evaluation recordings out of template selection and threshold tuning. For labeled collection, set the firmware's window hop to 100 samples to avoid overlap between adjacent windows; the normal default is a 50-sample hop.

| File | Contents |
| --- | --- |
| `data/recording.jsonl` | Valid, nonduplicate incoming windows with laptop reception time |
| `data/dataset/train.jsonl` | Accepted training records |
| `data/dataset/evaluation.jsonl` | Accepted evaluation records |
| `data/dataset/sessions.json` | Persistent performer and split assignment for each session |

Accepted records include IDs, label, split, timestamps, the original motion window, and quality hints. Each session belongs to one performer and one split; use a new session ID to change either. Raw logging continues even when a preview is discarded. Accepted recordings persist across restarts; armed captures and unaccepted previews do not.

## Recognition and evaluation

Each training record becomes a template. Training and live windows share preprocessing: divide acceleration by 9.81 and gyroscope values by 1.0, preserving all 100 samples in axis order `ax, ay, az, gx, gy, gz`.

DTW aligns the six-axis sequences and selects the nearest template. Smaller distance means a closer match, not a confidence percentage. With `--max-distance`, a distance strictly above the threshold produces `unknown` and no action.

### Live action gating

The server remembers the latest 512 `(device_id, boot_id, seq)` identities and suppresses duplicates before recording or recognition.

Each device/boot pair starts armed. After an actionable gesture is processed, its gate waits for **two consecutive `idle` predictions** before permitting another action. `unknown` and `ordinary_movement` do not rearm it. Sequence gaps interrupt the idle streak; older or equal sequence numbers cannot advance the gate. A separate one-second cooldown applies across live actions.

For example, `increase → increase → idle → idle → increase` can produce two increases. Reliable idle templates are necessary. Restarting the server clears gate and duplicate history; a new boot ID gets a fresh gate.

### Offline evaluation

Evaluate independent recordings without starting the broker, server, or browser:

```powershell
.\.venv\Scripts\python.exe recognition.py --train data/dataset/train.jsonl --replay data/dataset/evaluation.jsonl --replay-split evaluation
```

Output includes expected and predicted labels, DTW distance, matching template, action, and aggregate matches. Evaluation rejects record IDs or sessions shared with training. Renaming copied recordings does not make them independent.

To check the training-data pipeline:

```powershell
.\.venv\Scripts\python.exe recognition.py --replay data/dataset/train.jsonl --replay-split train
```

Training self-matches check consistency, not independent accuracy. Repeat `--exclude-session SESSION_ID` to omit practice sessions from offline inputs. Supply the same `--max-distance` to replay and live startup when comparing results.

Adding `--send-actions` sends actionable replay predictions to a running server after an Enter prompt for each action. Replay uses the manual endpoint and bypasses the live gate and cooldown. Offline classification does not evaluate continuous gesture gating.

## Hardware and MQTT

See [firmware/README.md](firmware/README.md) for pin assignments, ESP-IDF configuration, build/flash instructions, and firmware message details.

Connect both boards and the laptop to the same network. Configure each board's MQTT URI with the laptop's Wi-Fi IPv4 address, such as `mqtt://192.168.1.42:1883`. Find the address with `ipconfig` on Windows. `127.0.0.1` on an ESP32 refers to that board.

The included broker listens on `0.0.0.0:1883` and allows anonymous connections for the trusted project network. Allow inbound TCP 1883 on the laptop's private network if needed. The dashboard listens on localhost.

| Topic | Publisher → subscriber | Payload |
| --- | --- | --- |
| `ee250/v1/remote/motion` | Remote → server | Six-axis motion window |
| `ee250/v1/remote/status` | Remote → server | Availability and diagnostics |
| `ee250/v1/light/cmd` | Server → output node | Requested on/off, brightness, sequence |
| `ee250/v1/light/state` | Output node → server | Applied state and command-sequence echo |
| `ee250/v1/light/status` | Output node → server | Availability and diagnostics |

Motion messages use schema version 1, nonempty device and boot IDs of at most 64 characters, nonnegative integer `seq` and `t0_ms`, a 50 Hz sample rate, and exactly 100 rows of six finite numbers. Units are `m/s^2` for acceleration and `rad/s` for gyroscope readings. Firmware timestamps measure milliseconds since boot; laptop reception timestamps provide wall-clock time.

Motion uses QoS 1. Light commands use non-retained QoS 0 and a unique sequence number. Only the latest pending command is tracked, with a five-second confirmation timeout. Device availability becomes unknown after 20 seconds without fresh status; the firmware's default heartbeat interval is five seconds.

The shared firmware status buffer is 1024 bytes to accommodate remote diagnostic reports. Rebuild and flash both nodes to apply firmware changes; changing local source does not update a board automatically.

## Testing

Run the existing Python suite from the project folder:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_dataset test_live_recognition test_duplicate_windows test_recognition test_hardware_bridge test_mqtt_integration
```

Tests cover dataset persistence and validation, recognition and rejection, action routing, duplicate suppression, gate behavior, availability, and light confirmation/failure handling. The MQTT integration test starts an isolated broker, recording-only server, and simulated output node.

Firmware host checks are available in `firmware/tools` with `make check`; they require a C compiler, Make, and Python. See the [firmware guide](firmware/README.md) for details.

## Validation and limitations

Software tests and simulators validate application behavior. Real-device delivery, sampling quality, gesture accuracy, audible playback, and physical LED operation require separate checks. Before a hardware demonstration:

- Build and flash both nodes; verify stationary IMU readings, real motion windows, and device-status reports.
- Collect real training and independent evaluation data from both performers; measure per-gesture accuracy and common confusions.
- Calibrate distance rejection and check idle rearming with continuous, overlapping windows, including missed or repeated actions.
- Verify physical LED response, playback, output limits, power cycles, network recovery, and a complete Music → Light → Music sequence.

Synthetic practice recordings check the pipeline and cannot establish gesture performance. Temperature control is not implemented.

## Project layout

| Path | Purpose |
| --- | --- |
| `server.py` | Dashboard/API, MQTT reception, live recognition, and action routing |
| `broker.py` | Local MQTT broker |
| `recognition.py` | DTW templates, preprocessing, rejection, and offline replay |
| `motion_schema.py` | Shared motion-window validation |
| `dataset.py` | Labeled capture, review, metadata, and persistence |
| `hardware_bridge.py` | Device status, light publishing, and confirmation tracking |
| `send_test.py` | Synthetic motion publisher |
| `simulate_light.py` | Simulated output node |
| `web/` | Dashboard, browser player, dataset tools, and styling |
| `firmware/remote-node/` | IMU sampling and motion publishing |
| `firmware/output-node/` | LED control and output-state reporting |
| `firmware/components/` | Shared networking and JSON helpers |
| `firmware/tools/` | Firmware host checks |
| `test_*.py` | Python unit and integration tests |

`receiver.py` and `templates/index.html` are a legacy Flask implementation with a different message format. Use `server.py` and `web/` for this application. `PROJECT_DECISIONS.md` and `firmware-review.md` preserve historical planning and review notes; their status statements may predate the code. The optional `build_schedule_docx.py` helper requires `python-docx`, which is not a runtime dependency.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Server exits with a training-file error | Use `--record-only` to collect data, or supply a valid, nonempty training file. |
| Windows save but recognition is disabled | Restart without `--record-only` after collecting training data. |
| Only the first live gesture acts | Check for `gesture_active`; include idle templates and allow two consecutive idle predictions. |
| Prediction is `out_of_order` | Increase `seq` within a boot and change `boot_id` when a board restarts its sequence. |
| Broker connection fails | Start `broker.py`; for boards, check the laptop IP, Wi-Fi, and firewall. |
| Port 8000 is occupied | Stop the other server, including any legacy receiver, or choose `--port`. |
| Motion is rejected | Compare shape, units, metadata, and finite numeric values with `motion_schema.py`. |
| Music does not play | Select a supported file, inspect Audio status, and retry Play / pause. Check explicit mute. |
| Requested light changes but the LED does not | Check node availability, confirmation, and reported output. Stop the simulator before using hardware. |
| Recognition says `processed` but light delivery fails | Gate processing and output confirmation are separate; restore connectivity and deliberately issue a new action. |

## Acknowledgment

Developed for EE250 with AI assistance in writing portions of the code and documentation.
