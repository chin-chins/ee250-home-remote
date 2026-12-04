# Gesture-controlled remote

## Current progress: recording tools and manual music playback

Use `server.py` with `web/index.html`, `web/main.js`, `web/dataset.js`, and `web/style.css`. This setup receives and saves motion windows over MQTT, provides labeled recording and signal-review tools, and controls local audio playback in the browser. Manual Music-mode controls and the built-in player exchange playback, volume, and mute state with the Python server.

Gesture recognition and gesture-driven playback are not implemented yet. Light-mode controls currently change requested software state only; MQTT light-command publishing and physical LED feedback still need integration. Real gesture-data collection and hardware verification remain separate from laptop-only tests. Person A reports firmware work through Day 8; that does not establish end-to-end compatibility with this server.

`receiver.py` and `templates/index.html` are the alternative earlier implementation. Do not run `receiver.py` alongside `server.py`: both default to port 8000. The current `send_test.py` sends sensor windows for `server.py`, rather than the gesture messages expected by `receiver.py`.

## First-time setup on Windows

Install Python, then open PowerShell in the project folder. If `.venv` does not exist, create it:

```powershell
python -m venv .venv
```

Install dependencies into that environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The commands below use the environment's Python directly, so activation is unnecessary. Dependencies are `paho-mqtt` for MQTT communication and `amqtt` for the local broker.

## Start and test locally

Open three PowerShell terminals in the project folder.

1. In terminal 1, start the broker and leave it running:

   ```powershell
   .\.venv\Scripts\python.exe broker.py
   ```

2. In terminal 2, start the server and leave it running:

   ```powershell
   .\.venv\Scripts\python.exe server.py
   ```

3. Open [the dashboard](http://127.0.0.1:8000) in a browser. Confirm the MQTT broker shows Connected.

4. In terminal 3, publish a simulated motion window:

   ```powershell
   .\.venv\Scripts\python.exe send_test.py
   ```

5. Confirm Motion windows and the saved-window count each increase by one, the device is `test-remote`, and recording shows Saved successfully. Repeat the publisher command to send another window.

The publisher sends one message containing 100 six-axis samples representing two seconds at 50 Hz. It publishes all samples at once; it does not read a physical sensor.

## Local music playback

1. In the dashboard's Music Player section, choose a local audio file supported by your browser. The file is played through a temporary browser URL; it is not uploaded to the Python server. Refreshing the page requires selecting the file again.
2. Use the built-in audio controls to play, pause, seek, change volume, or mute. Selecting a different file pauses the old track and reports paused state to the server; the new track does not automatically start.
3. In Music mode, the dashboard's **Toggle** button requests play/pause. **Increase** and **Decrease** adjust volume by 10 percentage points, bounded to 0–100. Use **Switch mode** to return to Music if Light is active. Light-mode buttons do not control the audio player.
4. The music card shows the browser player's actual playing/paused state and rounded volume percentage. The current display labels audio **Muted** when either the player's mute setting is enabled or volume is 0%; otherwise it shows **Unmuted**. With no audio source, it shows **No file selected**. The label combines two conditions: setting volume to zero does not enable the player's separate mute setting, and raising volume restores sound only if that mute setting is disabled.

The dashboard polls server state once per second. Built-in player events update the music card locally and report changes to the server. Requests are queued, and refresh checks avoid applying a response made stale by a newer local update. Expected-state checks avoid reporting server-requested player changes back unnecessarily.

### Playback and reporting errors

- **Audio status** displays the selected filename, a request to select a file, or a playback-specific error.
- **Reporting status** separately displays Sending server update, Server update confirmed, or a failure explaining that browser and server state may differ. Confirmation refers to the completed request; it is not a guarantee that all earlier failed updates were recovered.
- **Dashboard connection errors** indicate that server state cannot be fetched. Broker connection status describes the server's MQTT connection, not whether audio is playing.

Requesting playback without a selected file reports `playing: false` instead of attempting playback. A failed `play()` call or an audio loading/decoding error displays an error, blocks further automatic play attempts, and attempts to report `playing: false`. Selecting a new file or explicitly pressing the dashboard's Music-mode Toggle button clears the block. Use that existing Toggle button for retry; there is no separate retry control. Browser playback restrictions or an unsupported file may still cause the retry to fail.

An audio error can appear alongside **Server update confirmed**: the file failed to load or play, but the server successfully accepted the paused-state report. The confirmation does not indicate successful playback.

Once the page is loaded, built-in player controls and the music card can continue working while the server is unavailable. Dashboard action buttons require the server, and player changes cannot be confirmed there during an outage. Failed updates are not automatically replayed after reconnection; later polling may reapply the server's last known state. A playback report in the console means a request was processed by the queue, not that audio necessarily played.

### Player-state endpoint

`POST /api/player-state` accepts a nonempty JSON object containing any subset of:

| Field | Accepted value |
| --- | --- |
| `playing` | Boolean |
| `volume` | Integer from 0 to 100, inclusive; booleans are rejected |
| `muted` | Boolean |

Unknown fields and invalid values receive HTTP 400. All supplied fields are validated before updating server state under the shared lock. Valid requests receive HTTP 200 with `{"ok": true}`. The endpoint records browser state; it does not verify physical audio output.

### Manual music checks

These are verification steps, not a claim that every case has passed:

- Select a supported track; check built-in and Music-mode dashboard play/pause controls, then let a short track end and confirm paused state.
- Change volume using both control paths. Check the 0% and 100% limits and the current Muted label at 0%. Verify that raising volume restores sound when the mute setting is disabled, while explicitly enabled mute remains active regardless of volume.
- Change tracks during playback. Confirm the new track remains paused and the selected filename updates.
- Refresh without selecting a file and press Toggle. Confirm the selection prompt appears and the dashboard does not remain Playing.
- Trigger a playback failure, confirm automatic attempts are blocked, and verify that a new file selection or Music-mode Toggle allows a deliberate retry.
- Leave the dashboard open, stop the Python server, and use the built-in player controls. Confirm the music card still updates and reporting errors do not overwrite the filename or playback error. Restart the server and inspect state before continuing.
- Test partial player-state updates and confirm empty objects, unknown fields, out-of-range volume, and incorrect types return HTTP 400 without partially changing state.

## Recordings

### Day 3: labeled dataset

Restart `server.py` after updating it, then refresh the dashboard. The **Labeled dataset** section captures one window at a time without changing the firmware message format.

1. Enter a performer ID and a unique session ID (letters, numbers, underscores, or hyphens).
2. Choose `switch_mode`, `increase`, `decrease`, `toggle`, `idle`, or `ordinary_movement` and select Training or Evaluation.
3. Click **Capture next window**, then send a window. For a laptop-only practice run, run `send_test.py` once. Practice recordings are synthetic; use session IDs such as `synthetic-practice` and keep them out of the real gesture dataset.
4. Inspect all six plots and the displayed metadata. Check for empty signals, flat peaks suggesting clipping, and inconsistent gesture shape or timing. Click **Accept labeled window** to save, or **Discard window** to try again. A capture does not automatically repeat.
5. Repeat for each label and both performers. Use distinct sessions for evaluation; never reuse evaluation recordings for training or threshold tuning. Record idle and ordinary movements in both sets.

Accepted windows append to `data/dataset/train.jsonl` or `data/dataset/evaluation.jsonl`. Each includes a record ID, gesture label, performer ID, session ID, reception time, original window, and basic quality hints. `data/dataset/sessions.json` locks each session to one performer and one split, including after restarting. Use a new session ID to change performer or split. Saved windows can be inspected using the latest-30 selector; all accepted windows remain on disk. Existing unlabeled recordings are preserved and are not automatically treated as training data.

An armed capture or unaccepted preview is held in memory and is lost when the server stops. Accepted recordings persist. The ordinary raw recording below continues independently, including discarded previews. Do not import that raw log directly into training/evaluation.

The plots assume axis order `ax, ay, az, gx, gy, gz`; confirm this with Person A. Automatic hints identify all-zero or nearly constant windows, not recognition accuracy or definitive clipping. Exact clipping checks require the sensor's configured measurement range. Flat individual axes can be normal, especially for idle recordings. Inspect consistency across saved examples before collecting a larger batch.

Capture begins with the next complete valid incoming window; there is no remote start trigger. Coordinate timing with the sender so the gesture fits inside the two-second window. This tool cannot establish that synthetic data or an arbitrary rolling window contains a correctly aligned real gesture.

Day 3 tooling can be checked with `.\.venv\Scripts\python.exe -m unittest -v test_dataset`. Real collection of all labels from both people, signal review, and usable training/evaluation sessions still require hardware and team participation.

Every valid incoming motion window is also automatically appended to the raw log, `data/recording.jsonl`, independently of labeled acceptance or discard. The folder and file are created on the first successful save. Each line is a separate JSON object containing `received_at` (laptop reception time in seconds) and `window` (the incoming sensor message).

Dashboard counts reset when the server restarts. The recording file persists, and later windows append to it. The `data/` folder is excluded from version control.

## Stop and restart

Press Ctrl+C in the server terminal, then in the broker terminal. Restart with the same commands. Restart the server after changing its Python code; refresh the browser after changing the dashboard HTML, JavaScript, or CSS. Refreshing clears the selected audio file and browser-only playback flags.

## Day 2 checks

- Valid input: each publisher run increases received and saved counts and adds one recording line.
- Invalid input: temporarily change `range(100)` to `range(99)` in `send_test.py`. The rejected count should increase without increasing received or saved counts. Restore `range(100)` afterward.
- Broker reconnection: stop and restart the broker while keeping the server running. Confirm Disconnected then Connected, and publish again to check reception resumes.
- Server disconnection: stop the server and confirm the dashboard reports it cannot reach the server and recording status becomes unavailable.
- Persistence: restart the server, publish again, and confirm earlier recording lines remain.

The user reported these laptop-side checks passed. Real ESP32 reception remains to be tested with Person A.

## Real ESP32 integration: verification pending

Use Person A's current sensor-publishing firmware for this test. The earlier smoke-test firmware only prints a heartbeat. Review the actual firmware message format before testing; reported firmware progress alone does not verify compatibility with the Python server.

Before that test:

- Confirm axis order, units, timestamp meaning, topic, sample rate, and window length with Person A. `server.py` currently requires schema version 1, nonempty string `device_id` and `boot_id`, nonnegative integer `seq` and `t0_ms`, 100 six-axis samples at 50 Hz, acceleration in `m/s^2`, and angular velocity in `rad/s`.
- Put the ESP32 and laptop on the same network.
- The broker listener in `broker.py` already uses `0.0.0.0:1883` to accept local-network connections. Restart the broker if its configuration changes.
- Run `ipconfig` and give Person A the laptop's active Wi-Fi IPv4 address. The ESP32 uses that address, port 1883, and topic `ee250/v1/remote/motion`. It must not use `127.0.0.1` as the laptop address.
- If needed, allow incoming TCP port 1883 through Windows Firewall for the private network. This development broker allows anonymous connections; keep it on the trusted project network.
- Keep the laptop server using its default local broker address. Stop the simulated publisher during the hardware test and confirm real readings reach the dashboard and recording file.

## Troubleshooting

- Connection refused when publishing: confirm the broker is running on port 1883.
- Port 8000 already in use: stop the other server instance, especially `receiver.py`.
- Rejected invalid motion window: compare the published JSON with `validate_window()` in `server.py`; check metadata, units, and all 100 six-axis rows.
- Save failed: inspect the server terminal for the file error and confirm the recording location is writable.
- Dashboard buttons work but no motion arrives: manual controls do not test MQTT reception. Run the publisher and watch the Motion windows count.
- Music will not start: select a supported local file, inspect Audio status, and retry deliberately with Music-mode Toggle. Check Reporting status separately for server-update failures.
- Music card changes while the server is stopped: this is expected; it displays local player state. A reporting failure means server state may differ.
- Console says playback reports completed but no song plays: the queue also handles manual actions and paused-state corrections. Check the actual player, music card, and error messages.

See `PROJECT_DECISIONS.md` for the server/dashboard direction and important planned changes.
