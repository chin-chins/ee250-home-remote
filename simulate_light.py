# Written with AI assistance.
"""Simulated MQTT output node for laptop integration; does not run C firmware."""
import argparse
import json
import threading
import uuid

import paho.mqtt.client as mqtt

PREFIX = "ee250/v1/light"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mqtt-host", default="127.0.0.1")
    parser.add_argument("--mqtt-port", type=int, default=1883)
    args = parser.parse_args()
    
    identity = {"schema_version": 1, "device_id": "simulated-light", "boot_id": uuid.uuid4().hex[:16]}
    
    output = {**identity, "on": False, "brightness": 50, "requested_brightness": -1,
              "duty": 0, "duty_max": 8191, "clamped": False, "cmd_seq": -1, "applied_ms": 0}
    
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    offline = {**identity, "online": False, "reason": "last_will"}
    client.will_set(f"{PREFIX}/status", json.dumps(offline), qos=1, retain=True)

    def status():
        client.publish(f"{PREFIX}/status", json.dumps({**identity, "online": True}), qos=1, retain=True)

    def connected(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            client.subscribe(f"{PREFIX}/cmd", qos=1)
            status()
            client.publish(f"{PREFIX}/state", json.dumps(output), qos=1, retain=True)

    def message(client, userdata, msg):
        try:
            command = json.loads(msg.payload)
            if not isinstance(command, dict) or type(command.get("schema_version")) is not int or command["schema_version"] != 1:
                raise ValueError("Invalid schema")
            if type(command.get("on")) is not bool or type(command.get("brightness")) is not int:
                raise ValueError("Invalid light setting")
            if type(command.get("seq")) is not int or not 0 <= command["seq"] < 2**53:
                raise ValueError("Invalid sequence")
            
            brightness = max(0, min(100, command["brightness"]))
            
            output.update(on=command["on"], brightness=brightness, requested_brightness=command["brightness"],
                          clamped=brightness != command["brightness"], cmd_seq=command["seq"],
                          duty=round((brightness / 100) ** 2.2 * 8191) if command["on"] else 0)
            
            client.publish(f"{PREFIX}/state", json.dumps(output), qos=1, retain=True)
            
            print(f"SIMULATED light: on={output['on']}, brightness={brightness}%, seq={command['seq']}", flush=True)
        
        except (ValueError, KeyError, TypeError):
            print("SIMULATOR rejected invalid command", flush=True)

    client.on_connect = connected
    client.on_message = message
    client.connect(args.mqtt_host, args.mqtt_port, 15)
    client.loop_start()
    print("SIMULATION ONLY: no physical LED or firmware is being tested. Ctrl+C to stop.", flush=True)
    
    try:
        while True:
            threading.Event().wait(5)
            if client.is_connected():
                status()
    except KeyboardInterrupt:
        if client.is_connected():
            client.publish(f"{PREFIX}/status", json.dumps(offline), qos=1, retain=True).wait_for_publish(timeout=2)
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
