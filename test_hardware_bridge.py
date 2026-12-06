# Written with AI assistance.
"""Firmware message compatibility and command confirmation checks."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import server
from hardware_bridge import HardwareBridge, PREFIX, TOPICS
from dataset import Dataset
from test_dataset import window

IDENTITY = {"schema_version": 1, "device_id": "light-test", "boot_id": "boot-test"}


class HardwareBridgeTests(unittest.TestCase):
    def setUp(self):
        self.bridge = HardwareBridge()
        self.client = Mock()
        self.client.is_connected.return_value = True
        self.client.publish.return_value.rc = 0
        self.bridge.connection(self.client, True)
        self.online()

    def online(self, retained=False):
        self.bridge.receive(f"{PREFIX}/light/status", {**IDENTITY, "online": True}, retained)

    def reply(self, **updates):
        return {**IDENTITY, "on": True, "brightness": 60, "duty": 100,
                "duty_max": 8191, "cmd_seq": self.bridge.seq, "clamped": False, **updates}

    def send(self):
        self.bridge.send({"on": True, "brightness": 60})

    def test_command_matches_firmware_and_requires_matching_reply(self):
        self.send()
        args, kwargs = self.client.publish.call_args
        self.assertEqual(args[0], f"{PREFIX}/light/cmd")
        self.assertEqual(kwargs, {"qos": 0, "retain": False})
        self.assertEqual(json.loads(args[1]), {"schema_version": 1, "on": True, "brightness": 60, "seq": self.bridge.seq})
        self.assertIsNone(self.bridge.snapshot()["light_reported"])
        self.bridge.receive(f"{PREFIX}/light/state", self.reply(cmd_seq=self.bridge.seq - 1))
        self.assertIsNotNone(self.bridge.pending)
        self.bridge.receive(f"{PREFIX}/light/state", self.reply())
        self.assertIsNone(self.bridge.pending)
        self.assertEqual(self.bridge.snapshot()["light_status"], "Confirmed by output node")

    def test_retained_or_other_boot_reply_cannot_confirm(self):
        self.send()
        self.bridge.receive(f"{PREFIX}/light/state", self.reply(), retained=True)
        self.assertIsNotNone(self.bridge.pending)
        self.bridge.receive(f"{PREFIX}/light/state", self.reply(boot_id="other"))
        self.assertIsNotNone(self.bridge.pending)

    def test_retained_or_stale_online_does_not_enable_commands(self):
        self.online(retained=True)
        self.send()
        self.client.publish.assert_not_called()
        self.online()
        self.bridge.devices["light"]["received_at"] -= 21
        self.send()
        self.client.publish.assert_not_called()

    def test_offline_or_disconnected_does_not_send_or_replay(self):
        self.bridge.receive(f"{PREFIX}/light/status", {**IDENTITY, "online": False, "reason": "last_will"})
        self.send()
        self.client.publish.assert_not_called()
        self.bridge.connection(self.client, False)
        self.send()
        self.client.publish.assert_not_called()
        self.bridge.connection(self.client, True)
        self.online()
        self.client.publish.assert_not_called()

    def test_timeout_failure_and_clamping_are_not_success(self):
        self.send()
        self.bridge.pending["sent_at"] -= 6
        self.assertIn("timed out", self.bridge.snapshot()["light_status"])
        self.client.publish.return_value.rc = 4
        self.send()
        self.assertIn("failed", self.bridge.snapshot()["light_status"])
        self.client.publish.return_value.rc = 0
        self.send()
        self.bridge.receive(f"{PREFIX}/light/state", self.reply(brightness=55, clamped=True))
        self.assertIn("different setting", self.bridge.snapshot()["light_status"])

    def test_disconnect_clears_pending_and_availability(self):
        self.send()
        self.bridge.connection(self.client, False)
        self.assertIsNone(self.bridge.pending)
        self.assertIn("unconfirmed", self.bridge.snapshot()["light_status"])
        self.assertIn("Unknown", self.bridge.snapshot()["light_node_status"])

    def test_malformed_feedback_is_rejected_without_state_changes(self):
        before = self.bridge.snapshot()
        for updates in ({"schema_version": True}, {"on": 1}, {"brightness": 101},
                        {"cmd_seq": True}, {"duty": 9000}, {"clamped": "false"}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                self.bridge.receive(f"{PREFIX}/light/state", self.reply(**updates))
        self.assertEqual(before, self.bridge.snapshot())

    def test_status_routed_separately_from_motion(self):
        with patch.object(server, "hardware", self.bridge), patch.object(server, "validate_window") as validate:
            server.on_message(self.client, {}, SimpleNamespace(
                topic=f"{PREFIX}/remote/status", retain=False,
                payload=json.dumps({**IDENTITY, "online": True}).encode()))
        validate.assert_not_called()
        self.assertEqual(self.bridge.snapshot()["remote_status"], "Online")

    def test_connect_subscribes_to_firmware_topics(self):
        with patch.object(server, "hardware", self.bridge), patch.dict(server.state):
            server.on_connect(self.client, {}, None, SimpleNamespace(is_failure=False), None)
        for topic in (*TOPICS, f"{PREFIX}/remote/motion"):
            self.client.subscribe.assert_any_call(topic, qos=1)

    def test_manual_and_live_action_share_hardware_path(self):
        with patch.object(server, "hardware", self.bridge), patch.dict(server.state, mode="light", light_on=False, brightness=50):
            server.perform_action("toggle")
        payload = json.loads(self.client.publish.call_args.args[1])
        self.assertTrue(payload["on"])
        self.assertEqual(payload["brightness"], 50)

    def test_live_prediction_publishes_to_same_output_node(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (patch.object(server, "hardware", self.bridge),
                  patch.object(server, "dataset", Dataset(root / "dataset")),
                  patch.object(server, "RECORDING_FILE", root / "recording.jsonl"),
                  patch.dict(server.state, mode="light", light_on=False, brightness=50, last_live_action_at=None),
                  patch.object(server, "predict_gesture", return_value={"label": "toggle", "distance": 0.1})):
                server.on_message(self.client, {"templates": []}, SimpleNamespace(
                    topic=f"{PREFIX}/remote/motion", payload=json.dumps(window()).encode()))
                self.assertEqual(server.state["last_recognition"]["status"], "processed")
        payload = json.loads(self.client.publish.call_args.args[1])
        self.assertTrue(payload["on"])
        self.assertEqual(payload["seq"], self.bridge.seq)


if __name__ == "__main__":
    unittest.main()
