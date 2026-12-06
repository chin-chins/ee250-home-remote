# Written with AI assistance.
"""Real local broker + Python server + simulated output node (no hardware)."""
import asyncio
import json
import socket
import subprocess
import sys
import unittest
import urllib.request
from pathlib import Path

from amqtt.broker import Broker

ROOT = Path(__file__).parent


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class MqttIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_dashboard_command_and_simulated_confirmation(self):
        mqtt_port, http_port = free_port(), free_port()
        broker = Broker({
            "listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{mqtt_port}"}},
            "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}},
        })
        await broker.start()
        processes = []

        def request(path, data=None):
            body = json.dumps(data).encode() if data is not None else None
            req = urllib.request.Request(f"http://127.0.0.1:{http_port}{path}", data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=2) as response:
                return json.load(response)

        async def wait_for(predicate):
            for _ in range(100):
                try:
                    result = await asyncio.to_thread(request, "/api/state")
                    if predicate(result):
                        return result
                except (OSError, ValueError):
                    pass
                await asyncio.sleep(0.1)
            self.fail("Timed out waiting for MQTT/dashboard state")

        try:
            for args in (["server.py", "--record-only", "--mqtt-port", str(mqtt_port), "--port", str(http_port)],
                         ["simulate_light.py", "--mqtt-port", str(mqtt_port)]):
                processes.append(subprocess.Popen([sys.executable, *args], cwd=ROOT,
                                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            await wait_for(lambda state: state["light_node_status"] == "Online")
            await asyncio.to_thread(request, "/api/action", {"gesture": "switch_mode"})
            await asyncio.to_thread(request, "/api/action", {"gesture": "toggle"})
            result = await wait_for(lambda state: state["light_status"] == "Confirmed by output node")
            self.assertTrue(result["light_reported"]["on"])
            self.assertEqual(result["light_reported"]["device_id"], "simulated-light")
            await asyncio.to_thread(request, "/api/action", {"gesture": "increase"})
            await wait_for(lambda state: state["light_status"] == "Confirmed by output node" and state["light_reported"]["brightness"] == 60)
            processes[1].terminate()
            await asyncio.to_thread(processes[1].wait, 5)
            # LWT is published when the broker notices the closed socket.
            await wait_for(lambda state: state["light_node_status"] == "Offline")
            await asyncio.to_thread(request, "/api/action", {"gesture": "toggle"})
            result = await wait_for(lambda state: state["light_status"].startswith("Not sent:"))
            self.assertTrue(result["light_reported"]["on"])
        finally:
            for process in processes:
                if process.poll() is None:
                    process.terminate()
                await asyncio.to_thread(process.wait, 5)
            await broker.shutdown()


if __name__ == "__main__":
    unittest.main()
