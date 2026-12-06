# Firmware progress review and test checklist

Reviewed December 5, 2026. Refreshed GitHub refs and reviewed `origin/firmware/person-a` at `cb4902786f0a21a922d4f40eb0fffe507ef2db57` against the current local `main` checkout. No branch switch, merge, flash, or source-code changes were performed.

## What can be checked off now

These are **implementation milestones confirmed by source review**, not proof that the boards work.

| Schedule area | What exists | Status you can honestly record |
| --- | --- | --- |
| A, Day 2: IMU reads and units | MPU-6050 I2C driver; accelerometer and gyro conversion to m/s^2 and rad/s; ax, ay, az, gx, gy, gz order | Code written; physical readings and timing unverified |
| A, Day 3: windows and publishing | 100-sample ring buffer, 50 Hz default, sequence and boot IDs, separate MQTT publisher and drop/error counters | Code written; real delivery unverified |
| A, Day 4: LED control | GPIO 18, PWM, on/off, gamma-adjusted brightness and bounds | Code written; LED wiring, flash and visible output unverified |
| A, Day 5: light messages | MQTT command parser, clamping, retained state report and command sequence echo | Code written; validation has gaps listed below; hardware test pending |
| A, Day 6: continuous transmission | Separate sampler/publisher tasks, 50-sample hop by default | Timing/stability test pending |
| A, Day 8: recovery and status | Wi-Fi retry/backoff, MQTT reconnect, retained last will and periodic status | Partial: status-buffer bug blocks normal remote online reports |
| A, Day 12: documentation | Board/sensor models, wiring, topics and build instructions | Draft exists; Windows instructions and installed toolchain compatibility need checking |
| B: dataset and action logic | Existing dataset and live-action test suites | 15 automated tests passed during this review; mocked predictions do not prove DTW accuracy |

Do not check off the hardware, joint integration, or reliability milestones based on the presence of code alone. Smoke-test execution, successful builds/flashes, wiring, secure mounting, power stability, and real sensor calibration cannot be established from this branch.

## Compatibility with your server

- Motion topic matches: `ee250/v1/remote/motion`.
- Default schema matches `motion_schema.validate_window`: version 1, identity/sequence/timestamp fields, 100 six-axis samples at 50 Hz, and SI units. This was checked in source; the C serializer host test was not run.
- `t0_ms` is time since boot. Compare timestamps only within the same `boot_id`; use reception time for wall-clock records.
- Your current broker already listens on `0.0.0.0:1883`. The firmware README warning that it still binds to localhost is outdated for your `main`.
- Your server subscribes only to motion. It does not subscribe to either device-status topic or to `ee250/v1/light/state`.
- Your server's light path calls `preview_light_command`; it does not publish to `ee250/v1/light/cmd`. Commands sent to the output node must include `schema_version: 1`, `on`, and `brightness`, with an optional `seq`.
- Your README is behind the actual server: live recognition and a one-second cooldown are already implemented.

## Issues to resolve before claiming integration complete

1. **Remote status cannot fit its buffer.** `firmware/components/app_net/app_net.c:26` reserves 320 bytes, including the terminating NUL. Reconstructing the exact compact status fields with ordinary values produces 357 bytes for the remote. The function detects overflow and skips publishing at line 251. Increase the capacity with headroom and verify both roles' real status messages. The light example was 291 bytes; larger counters and values also need room. Motion publishing uses a different buffer, so this bug does not by itself block motion windows.
2. **Physical light control is not connected to the server.** Add command publishing plus state/status subscriptions before expecting dashboard or gesture light actions to affect the LED. Show confirmed state separately from requested state, and keep retained state separate from current node availability.
3. **The available training set is entirely synthetic.** The local training file has two `test-remote` records, both labeled `increase`. With those as its only templates, the current nearest-template recognizer cannot demonstrate the other gestures or reject unrelated motion. Collect real examples of all four gestures plus idle/ordinary movement, with independent evaluation sessions.
4. **Overlap and cooldown do not guarantee one action per gesture.** Firmware defaults to a two-second window every second. The server permits an action once one second has elapsed, so the same gesture in adjacent overlapping windows can act twice. QoS 1 duplicates are also not deduplicated by device/boot/sequence. Test repeated-trigger behavior before checking off reliability.
5. **Command validation is permissive.** `firmware/output-node/main/main.c:101` compares the integer conversion of the schema version; a fractional version such as 1.9 can pass. A provided nonnumeric `seq` is silently treated as absent, and numeric sequence values are cast without integer/range checks at line 124. Tighten these rules if strict versioning and acknowledgment matching are required. Fractional brightness is truncated to an integer; document or reject that behavior.
6. **Build compatibility is unverified.** The firmware documentation targets ESP-IDF 5.x; the discovered local installation is 6.0.2. No full ESP-IDF build, C serializer host test, flash, or serial test was completed in this review. `idf.py`, `make`, and a host C compiler were not available on the current shell path; an Espressif cross-compiler installation was found. Use the documented 5.x environment or explicitly validate/port to 6.x before calling the build verified.

## Test next: remote to laptop

Run with the remote firmware from your partner's branch and your current Python/web code. Keep the two code versions together for integration; do not replace your newer server with the older server snapshot on her branch.

1. Build/flash the remote for the actual board, setting Wi-Fi credentials and `APP_MQTT_URI` to `mqtt://LAPTOP_WIFI_IPV4:1883`. Keep 50 Hz and 100 samples. For labeled collection set `REMOTE_WINDOW_HOP_SAMPLES=100` to avoid sharing samples between adjacent captures.
2. Start the broker and server in separate PowerShell terminals:

   ```powershell
   .\.venv\Scripts\python.exe broker.py
   ```

   ```powershell
   .\.venv\Scripts\python.exe server.py
   ```

3. Open http://127.0.0.1:8000. Keep music paused and do not treat predictions from the synthetic training set as meaningful. Stop `send_test.py` during this check.
4. Hold the remote still during startup. Confirm serial output reports an acceleration magnitude near 9.8 m/s^2 and gyro axes near zero. Rotate and move it to confirm changing axes; near-zero acceleration on every axis at rest is a failure.
5. Confirm the dashboard device is `remote-...`, not `test-remote`; motion and saved counts increase while invalid counts stay unchanged. Inspect all six plots and new raw recordings.
6. Check consecutive sequences and timestamps within one boot: normally about 1000 ms between starts at hop 50, or 2000 ms at hop 100. Sequence gaps indicate missing windows; the advertised 50 Hz field alone does not measure actual timing. Inspect serial late-sample and I2C errors; after the status fix, inspect the counters over MQTT too.
7. Capture, accept, reload, and inspect one real labeled window before collecting a large dataset. Then collect all labels from both performers, keeping training and evaluation sessions separate.

Check off after passing: **real sensor samples reach laptop**, **real motion windows are saved**, and the corresponding recording/plotting workflow. Full dataset collection and gesture accuracy remain separate checks.

## Test next: output node independently

Build/flash the output node and connect the LED through its resistor using the documented GPIO 18 wiring. Start the laptop broker. Subscribe with an MQTT client to `ee250/v1/light/state` and `ee250/v1/light/status` so you can compare replies with the actual LED.

A PowerShell-compatible test publish using the existing Python environment:

```powershell
.\.venv\Scripts\python.exe -c "import json; from paho.mqtt.publish import single; single('ee250/v1/light/cmd', json.dumps({'schema_version':1,'on':True,'brightness':70,'seq':1}), hostname='127.0.0.1', qos=1)"
```

Repeat with a new sequence number for each case:

| Test | Expected result |
| --- | --- |
| On at 10, 50, 100 | LED visibly increases; state echoes matching command sequence and brightness |
| Off at 70, then on at 70 | LED off, then restored to the requested level; off-state duty is zero |
| On at 0 | No visible light and zero PWM duty, even though logical `on` can remain true |
| Brightness -10 and 110 | Clamped to default 0 and 100; reply reports requested/applied values and `clamped: true` |
| Missing on or brightness; on as a string; malformed JSON | No new command applied; rejection counter rises in a subsequent status report |
| Fresh MQTT subscriber after a command | Receives retained state without sending another command |

The retained state's `brightness` is the stored setting; it may remain 70 while `on` is false. Compare `on` and `duty` with the physical LED, not brightness alone.

Check off after passing: **independent physical LED on/off and brightness**, **command application and clamping**, and **state reporting**. Dashboard-controlled and gesture-controlled lighting remain pending until server integration.

## Test last: recovery and complete demonstration

- [ ] Fix remote status size, then confirm online reports and counters from both nodes.
- [ ] Power-cycle each board: stable device ID, new boot ID, fresh status, and resumed motion/command handling.
- [ ] Stop/restart the broker while keeping the boards powered: both reconnect and the output node republishes its actual state.
- [ ] Interrupt Wi-Fi and restore it: both recover without manual reset.
- [ ] With the broker running, remove board power: retained offline last will eventually appears. It is not instantaneous; keepalive is 15 seconds. Broker outages require separate server-side connection handling.
- [ ] Run a longer session and inspect resets, sequence gaps, I2C errors, late samples, drop counters, and free heap.
- [ ] With real templates, perform one gesture at a time; confirm exactly one action for each, including across adjacent overlapping windows.
- [ ] Test idle and ordinary motion for accidental commands; evaluate fresh recordings excluded from training.
- [ ] After the light path is connected, demonstrate play/pause, volume, Music -> Light, LED toggle/brightness, and Light -> Music, with dashboard feedback matching actual outputs.

These are the checks needed before marking the joint Day 6-9 milestones complete. Optional temperature is not implemented merely because the output-node configuration exposes a flag.
