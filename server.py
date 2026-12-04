"""Day-one dashboard and MQTT receiver. AI-assisted starter implementation."""
import argparse
import json
import logging
import math
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import paho.mqtt.client as mqtt
# import dataset.py to access Dataset class and quality_report func 
from dataset import Dataset

PREFIX = "ee250/v1"
ROOT = Path(__file__).parent
RECORDING_FILE = ROOT / "data" / "recording.jsonl"
dataset = Dataset(ROOT / "data" / "dataset")
lock = threading.Lock()
state = {
    "broker_connected": False, "mode": "music", "volume": 50,
    "playing": False, "muted": False, "brightness": 50, "light_on": False,
    "light_status": "Hardware integration pending",
    "last_gesture": None, "motion_windows": 0, "last_motion_at": None,
    "last_device": None, "invalid_messages": 0,
    "recording_state": "Waiting for data",
    "recorded_windows": 0,
}


def validate_window(msg):
    if not isinstance(msg, dict) or msg.get("schema_version") != 1:
        raise ValueError("Expected schema_version 1")
    for key in ("device_id", "boot_id"):
        if not isinstance(msg.get(key), str) or not msg[key] or len(msg[key]) > 64:
            raise ValueError(f"Invalid {key}")
    for key in ("seq", "t0_ms"):
        if type(msg.get(key)) is not int or msg[key] < 0:
            raise ValueError(f"Invalid {key}")
    if msg.get("sample_rate_hz") != 50 or msg.get("units") != {"accel": "m/s^2", "gyro": "rad/s"}:
        raise ValueError("Expected 50 Hz and SI units")
    samples = msg.get("samples")
    if not isinstance(samples, list) or len(samples) != 100:
        raise ValueError("Expected exactly 100 samples")
    for row in samples:
        if not isinstance(row, list) or len(row) != 6:
            raise ValueError("Expected six axes per sample")
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in row):
            raise ValueError("Samples must contain finite numbers")


def on_connect(client, userdata, flags, reason_code, properties):
    with lock:
        state["broker_connected"] = not reason_code.is_failure
    if not reason_code.is_failure:
        client.subscribe(f"{PREFIX}/remote/motion", qos=1)


def on_disconnect(client, userdata, flags, reason_code, properties):
    with lock:
        state["broker_connected"] = False


def on_message(client, userdata, message):
    try:
        if len(message.payload) > 65536:
            raise ValueError("Payload too large")
        msg = json.loads(message.payload)
        validate_window(msg)
        dataset.capture(msg)

        with lock:
            state["motion_windows"] += 1
            state["last_motion_at"] = time.time()
            state["last_device"] = msg["device_id"]
        
        try:
            # creates data directory to store motion windows (if it already doesn't exist)
            RECORDING_FILE.parent.mkdir(parents=True, exist_ok=True)

            record = {
                "received_at": time.time(),
                "window": msg,
            }

            # opens file in append mode to save motion window data 
            with RECORDING_FILE.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record) + "\n")

        except OSError:
            logging.exception("Could not save motion window")
            with lock:
                state["recording_state"] = "Save failed"
            return 

        print(f"Received motion window {msg['seq']} from {msg['device_id']}")
        
        with lock:
            state["recording_state"] = "Saved successfully"
            state["recorded_windows"] += 1
            
    except (ValueError, TypeError, KeyError):
        logging.warning("Rejected invalid motion window")
        with lock:
            state["invalid_messages"] += 1


def apply_action(gesture):
    if gesture not in {"switch_mode", "increase", "decrease", "toggle"}:
        raise ValueError("Unknown gesture")

    light_command = None

    with lock:
        prev_on = state["light_on"]
        prev_brightness = state["brightness"]

        state["last_gesture"] = gesture
        if gesture == "switch_mode":
            state["mode"] = "light" if state["mode"] == "music" else "music"
        elif gesture == "toggle":
            key = "playing" if state["mode"] == "music" else "light_on"
            state[key] = not state[key]
        else:
            key = "volume" if state["mode"] == "music" else "brightness"
            state[key] = max(0, min(100, state[key] + (10 if gesture == "increase" else -10)))

        if state["light_on"] != prev_on or state["brightness"] != prev_brightness:
            light_command = {
                "on": state["light_on"],
                "brightness": state["brightness"],
            }

    return light_command

# temp function until hardware integration 
def preview_light_command(command):
    print(f"Light command preview: On: {command['on']}, Brightness: {command['brightness']}%")
    return "Hardware integration pending"

class Handler(BaseHTTPRequestHandler):
    def respond(self, code, payload, content_type="application/json"):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.respond(200, (ROOT / "web" / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            with lock:
                snapshot = dict(state)
            snapshot["dataset_revision"] = f"{dataset.instance_id}:{dataset.revision}"
            self.respond(200, snapshot)
        elif self.path == "/api/dataset":
            try:
                self.respond(200, dataset.snapshot())
            except (OSError, ValueError):
                self.respond(500, {"error": "Could not read dataset files"})
        elif self.path == "/dataset.js":
            self.respond(200, (ROOT / "web" / "dataset.js").read_bytes(), "text/javascript; charset=utf-8")
        elif self.path == "/style.css":
            self.respond(200, (ROOT / "web" / "style.css").read_bytes(), "text/css; charset=utf-8")
        elif self.path == "/main.js":
            self.respond(200, (ROOT / "web" / "main.js").read_bytes(), "text/javascript; charset=utf-8")
        else:
            self.respond(404, {"error": "Not found"})

    def do_POST(self):
        if self.path not in {"/api/action", "/api/dataset/arm", "/api/dataset/review", "/api/player-state"}:
            self.respond(404, {"error": "Not found"})
            return
        
        # This dashboard is local-only; reject cross-site browser requests.
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.respond(403, {"error": "Local requests only"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024:
                raise ValueError("Invalid body length")
            
            payload = json.loads(self.rfile.read(size))

            if not isinstance(payload, dict):
                raise ValueError("Expected an object")
            if self.path == "/api/dataset/arm":
                dataset.arm(payload)
            elif self.path == "/api/dataset/review":
                dataset.review(payload)
            elif self.path == "/api/player-state":
                # define allowed fields
                allowed_fields = {"playing", "volume", "muted"}

                # reject empty payload and unsupported fields 
                if not payload or not set(payload).issubset(allowed_fields): 
                    raise ValueError("Empty payload or unexpected field")

                updates = {}

                for field, value in payload.items():
                    # validate field 
                    if field == "playing" or field == "muted":
                        if not type(value) is bool:
                            raise ValueError("Expected a boolean for playing/muted")

                    elif field == "volume":
                        if not type(value) is int or value > 100 or value < 0:
                            raise ValueError("Expected an integer from 0 to 100 for volume")

                    updates[field] = value
                
                # aquire lock and assign updated playback values 
                with lock:
                    state.update(updates)
            else:
                if not isinstance(payload.get("gesture"), str):
                    raise ValueError("Expected a gesture string")
                command = apply_action(payload["gesture"])
                if (command) is not None:
                    command_preview = preview_light_command(command)
                    with lock:
                        state['light_status'] = command_preview

            self.respond(200, {"ok": True})
            
        except (ValueError, TypeError) as error:
            self.respond(400, {"error": str(error)})
        except OSError:
            logging.exception("Dataset write failed")
            self.respond(500, {"error": "Could not save dataset; check the server terminal"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mqtt-host", default="127.0.0.1")
    parser.add_argument("--mqtt-port", type=int, default=1883)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.connect_async(args.mqtt_host, args.mqtt_port, 30)
    client.loop_start()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Dashboard: http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
