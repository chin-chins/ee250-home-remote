# Project decisions and important changes

Use this file to record major design decisions, why they matter, and the work needed to implement them. An entry documents a plan unless its status explicitly says it is implemented and verified.

## 2026-11-26 — Server and dashboard pair

**Status:** Recommended direction recorded; migration and end-to-end verification remain pending.

### Direction

Continue development with **`server.py` + `web/index.html`** as the main server/dashboard pair. The alternative pair is **`receiver.py` + `templates/index.html`**. Keep the alternative available during the transition; avoid adding features to both pairs.

### Why

- `receiver.py` currently expects messages containing `device_id` and a preselected `gesture`. The current `send_test.py` matches that format, so received messages appear in its terminal.
- Gesture recognition needs raw accelerometer and gyroscope data. `server.py` already validates incoming motion windows and reports received-window counts and connection status to its dashboard.
- Working manual buttons in the `server.py` dashboard verify its web controls, but do not verify MQTT reception or sensor delivery.

### Current issues that explain the different behavior

- In `templates/index.html`, `mqttSatus` is declared but `mqttStatus` is used afterward. This raises a JavaScript error before the message fields update. The dashboard can therefore show unknown connection status even while `receiver.py` receives MQTT messages.
- `send_test.py` currently sends a gesture message, which does not satisfy the sensor-window format expected by `server.py` and is rejected.
- `server.py` updates dashboard counters for accepted windows; it does not print each accepted window to the terminal. Check the dashboard's Motion windows count when testing reception.
- Both servers default to port `8000`. Run only one at a time so it is clear which dashboard is being tested.

### Required changes and checks

- [ ] Update `send_test.py` to publish realistic sensor windows to `ee250/v1/remote/motion` matching `server.py` validation:
  - `schema_version`: `1`
  - Nonempty `device_id` and `boot_id` strings, each at most 64 characters
  - Nonnegative integer `seq` and `t0_ms`
  - `sample_rate_hz`: `50`
  - `units`: `{"accel": "m/s^2", "gyro": "rad/s"}`
  - `samples`: exactly 100 rows, each containing six finite numeric values
- [ ] Agree with Person A on the six-axis ordering, timestamp meaning, and the complete message format before integrating firmware. The current validator checks row length but does not establish axis ordering.
- [ ] Add basic saving of accepted motion windows to local files. Labeled recordings with performer/session identifiers are Day 3 work.
- [ ] Test broker + `server.py` + updated sample publisher together. Verify the motion-window count increases and recordings contain the published samples.
- [ ] Verify dashboard connection status during broker disconnection and reconnection.
- [ ] With Person A, verify real ESP32 sensor windows reach the laptop and are saved. Local sample messages do not establish hardware integration.
- [ ] Once the main pair works, decide whether to remove or clearly mark the alternative pair as legacy. If the alternative remains in use, fix its dashboard variable typo.

**Implementation boundary:** This entry records the direction and outstanding work. It does not change the server, dashboard, publisher, or firmware.
