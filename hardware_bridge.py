# Written with AI assistance.
"""MQTT interface to the existing ESP32 firmware; no firmware changes required."""
import json
import threading
import time

PREFIX = "ee250/v1"
TOPICS = tuple(f"{PREFIX}/{path}" for path in (
    "remote/status", "light/status", "light/state",
))


def identity(message):
    if not isinstance(message, dict) or type(message.get("schema_version")) is not int or message["schema_version"] != 1:
        raise ValueError("Expected schema version 1")
    for key in ("device_id", "boot_id"):
        if not isinstance(message.get(key), str) or not 1 <= len(message[key]) <= 64:
            raise ValueError(f"Invalid {key}")


class HardwareBridge:
    def __init__(self):
        self.lock = threading.RLock()
        self.client = None
        self.connected = False

        self.devices = {"remote": None, "light": None}
        self.reported = None
        self.pending = None
        self.result = "No light command sent"
        # Fits exactly in the firmware's JSON double and differs across server runs.
        self.seq = time.time_ns() // 1000

    # called when server connects to/disconnects from broker
    # clears old availability into, marks any pending command as unconfirmed
    def connection(self, client, connected):
        with self.lock:
            self.client = client
            self.connected = connected
            self.devices = {"remote": None, "light": None}
            if self.pending:
                self.pending = None
                self.result = "Connection changed; last command unconfirmed. Send again deliberately."

    def receive(self, topic, message, retained=False):
        identity(message)
        
        with self.lock:
            if topic.endswith("/status"):
                if type(message.get("online")) is not bool:
                    raise ValueError("Expected boolean online")
                role = topic.split("/")[-2]
                self.devices[role] = {**message, "received_at": time.monotonic(), "retained": retained}
                if role == "light" and not message["online"] and self.pending:
                    self.pending = None
                    self.result = "Light disconnected; last command unconfirmed"
                return
            
            if type(message.get("on")) is not bool:
                raise ValueError("Expected boolean on")
            for key, minimum, maximum in (("brightness", 0, 100), ("cmd_seq", -1, 2**53 - 1),
                                           ("duty", 0, 2**32 - 1), ("duty_max", 1, 2**32 - 1)):
                value = message.get(key)
                if type(value) is not int or not minimum <= value <= maximum:
                    raise ValueError(f"Invalid {key}")
            
            if message["duty"] > message["duty_max"] or type(message.get("clamped")) is not bool:
                raise ValueError("Invalid output state")
           
            self.reported = {**message, "retained": retained}
            pending = self.pending
            
            if pending and not retained and message["cmd_seq"] == pending["seq"]:
                if pending["device_id"] == message["device_id"] and pending["boot_id"] == message["boot_id"]:
                    matches = message["on"] == pending["on"] and message["brightness"] == pending["brightness"]
                    self.result = "Confirmed by output node" if matches else "Output node applied a different setting (check limits)"
                    self.pending = None

    def _availability(self, role):
        device = self.devices[role]
        
        if not self.connected:
            return "Unknown (broker disconnected)"
        if device is None:
            return "Unknown (no status received)"
        if not device["online"]:
            return "Offline"
        # Retained online reports are historical until a fresh heartbeat arrives.
        if device["retained"] or time.monotonic() - device["received_at"] > 20:
            return "Unknown (waiting for fresh status)"
        return "Online"

    def send(self, command):
        with self.lock:
            self.pending = None
            
            if not self.connected or self.client is None or not self.client.is_connected():
                self.result = "Not sent: broker disconnected"
                return
            if self._availability("light") != "Online":
                self.result = "Not sent: light node is offline or awaiting fresh status"
                return
            
            self.seq += 1
            device = self.devices["light"]
            payload = {"schema_version": 1, **command, "seq": self.seq}
            self.pending = {**payload, "device_id": device["device_id"], "boot_id": device["boot_id"],
                            "sent_at": time.monotonic()}
            self.result = "Pending output-node confirmation"
            
            try:
                # QoS 0 deliberately avoids Paho replaying queued commands after reconnect.
                # Firmware accepts QoS 0; application confirmation comes from light/state.
                info = self.client.publish(f"{PREFIX}/light/cmd", json.dumps(payload), qos=0, retain=False)
                if info.rc != 0:
                    raise OSError(f"MQTT publish failed ({info.rc})")
            except (OSError, ValueError, RuntimeError):
                self.pending = None
                self.result = "Send failed; output unconfirmed"

    def snapshot(self):
        with self.lock:
            if self.pending and time.monotonic() - self.pending["sent_at"] > 5:
                self.pending = None
                self.result = "Confirmation timed out; output unconfirmed"
            
            return {"remote_status": self._availability("remote"),
                    "light_node_status": self._availability("light"),
                    "light_reported": dict(self.reported) if self.reported else None,
                    "light_status": self.result}
