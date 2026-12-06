# Written with AI assistance.
"""Check duplicate suppression independently of recognition and hardware."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import server
from dataset import Dataset
from test_dataset import CONFIG, window


class DuplicateWindowTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dataset = Dataset(root / "dataset")
        self.enterContext(patch.object(server, "dataset", self.dataset))
        self.enterContext(patch.object(server, "RECORDING_FILE", root / "raw.jsonl"))
        self.enterContext(patch.dict(
            server.state,
            motion_windows=0, recorded_windows=0, duplicate_windows=0,
            invalid_messages=0, mode="music", volume=50, playing=False,
            last_recognition=None, last_live_action_at=None,
        ))
        self.userdata = {"templates": [], "record_only": True}

    def send(self, **changes):
        payload = {**window(), **changes}
        server.on_message(
            None, self.userdata,
            SimpleNamespace(payload=json.dumps(payload).encode("utf-8")),
        )

    def raw_records(self):
        return [json.loads(line) for line in server.RECORDING_FILE.read_text().splitlines()]

    def test_duplicate_skips_raw_recording_and_armed_capture(self):
        self.send()
        # A retransmission must not fill a newly armed capture.
        self.dataset.arm(CONFIG)
        with patch.object(server, "predict_gesture") as predict:
            self.send()
            predict.assert_not_called()
        self.assertIsNotNone(self.dataset.armed)
        self.assertIsNone(self.dataset.pending)
        self.assertEqual(len(self.raw_records()), 1)
        self.assertEqual(server.state["motion_windows"], 1)
        self.assertEqual(server.state["recorded_windows"], 1)
        self.assertEqual(server.state["duplicate_windows"], 1)
        self.assertEqual(server.state["invalid_messages"], 0)
        self.assertIsNone(server.state["last_recognition"])
        self.assertEqual(server.state["volume"], 50)

    def test_new_sequence_is_not_a_duplicate(self):
        self.send(seq=0)
        self.send(seq=1)
        self.assertEqual(len(self.raw_records()), 2)
        self.assertEqual(server.state["duplicate_windows"], 0)

    def test_new_boot_is_not_a_duplicate(self):
        self.send()
        self.send(boot_id="another-boot")
        self.assertEqual(len(self.raw_records()), 2)
        self.assertEqual(server.state["duplicate_windows"], 0)

    def test_another_device_is_not_a_duplicate(self):
        self.send()
        self.send(device_id="another-remote")
        self.assertEqual(len(self.raw_records()), 2)
        self.assertEqual(server.state["duplicate_windows"], 0)

    def test_invalid_window_does_not_reserve_its_identity(self):
        self.send(samples=[])
        self.send()
        self.assertEqual(len(self.raw_records()), 1)
        self.assertEqual(server.state["invalid_messages"], 1)
        self.assertEqual(server.state["duplicate_windows"], 0)

    def test_history_is_bounded_and_oldest_identity_expires(self):
        with patch.object(server, "MAX_SEEN_WINDOWS", 2):
            for seq in range(3):
                self.send(seq=seq)
            self.assertEqual(
                [key[2] for key in self.userdata["seen_windows"]], [1, 2],
            )
            self.send(seq=2)  # Still remembered: suppress it.
            self.send(seq=0)  # Evicted: accepted again.
        self.assertEqual(len(self.userdata["seen_windows"]), 2)
        self.assertEqual(len(self.raw_records()), 4)
        self.assertEqual(server.state["duplicate_windows"], 1)

    def test_duplicate_never_reaches_prediction_or_action_again(self):
        self.userdata["record_only"] = False
        prediction = {"label": "increase", "distance": 0.25}
        with (
            patch.object(server, "predict_gesture", return_value=prediction) as predict,
            patch.object(server.time, "monotonic", return_value=0.0) as clock,
        ):
            self.send()
            clock.return_value = 10.0  # Well beyond the cooldown.
            self.send()
        predict.assert_called_once()
        self.assertEqual(server.state["volume"], 60)
        self.assertEqual(server.state["last_live_action_at"], 0.0)
        self.assertEqual(server.state["duplicate_windows"], 1)
        self.assertEqual(len(self.raw_records()), 1)


if __name__ == "__main__":
    unittest.main()
