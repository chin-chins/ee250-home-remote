# Written with AI assistance.
"""Run with .venv/Scripts/python.exe -m unittest -v test_dataset."""
import copy
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

import server
from dataset import Dataset


def window():
    return {"schema_version": 1, "device_id": "test-remote", "boot_id": "test-boot",
            "seq": 0, "t0_ms": 0, "sample_rate_hz": 50,
            "units": {"accel": "m/s^2", "gyro": "rad/s"},
            "samples": [[i / 100, 0, 9.81, 0, 0, 0] for i in range(100)]}


CONFIG = {"performer_id": "person-b", "session_id": "session-01",
          "label": "increase", "split": "train"}


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.dataset = Dataset(self.root / "dataset")

    def tearDown(self):
        self.temp.cleanup()

    def test_review_and_restart_preserve_metadata_and_split(self):
        self.dataset.arm(CONFIG)
        first = window()
        self.dataset.capture(first)
        self.dataset.capture({**first, "seq": 1})
        pending = self.dataset.snapshot()["pending"]
        self.assertEqual(pending["window"]["seq"], 0)
        self.assertFalse((self.root / "dataset/train.jsonl").exists())
        self.dataset.review({"action": "accept", "record_id": pending["record_id"]})
        with self.assertRaises(ValueError):
            self.dataset.review({"action": "accept", "record_id": pending["record_id"]})
        restarted = Dataset(self.root / "dataset")
        snapshot = restarted.snapshot()
        self.assertEqual(snapshot["counts"], {"train": 1, "evaluation": 0})
        for key, value in CONFIG.items():
            self.assertEqual(snapshot["recent"][0][key], value)
        with self.assertRaises(ValueError):
            restarted.arm({**CONFIG, "split": "evaluation"})
        with self.assertRaises(ValueError):
            restarted.arm({**CONFIG, "performer_id": "person-a"})
        restarted.arm({**CONFIG, "session_id": "session-eval", "split": "evaluation"})
        restarted.capture(first)
        restarted.review({"action": "accept", "record_id": restarted.pending["record_id"]})
        self.assertEqual(restarted.snapshot()["counts"], {"train": 1, "evaluation": 1})

    def test_cancel_discard_and_validation(self):
        for key, value in [("performer_id", "../bad"), ("session_id", ""),
                           ("label", "unknown"), ("split", "other")]:
            with self.assertRaises(ValueError):
                self.dataset.arm({**CONFIG, key: value})
        self.dataset.arm(CONFIG)
        self.dataset.review({"action": "cancel"})
        self.dataset.capture(window())
        self.assertIsNone(self.dataset.pending)
        self.dataset.arm(CONFIG)
        flat = window()
        flat["samples"] = [[0] * 6 for _ in range(100)]
        self.dataset.capture(flat)
        self.assertEqual(len(self.dataset.pending["quality"]["warnings"]), 2)
        self.dataset.review({"action": "discard", "record_id": self.dataset.pending["record_id"]})
        self.assertEqual(self.dataset.snapshot()["counts"]["train"], 0)

    def test_mqtt_validation_precedes_capture_and_keeps_raw_recording(self):
        old_dataset, old_file = server.dataset, server.RECORDING_FILE
        old_state = copy.deepcopy(server.state)

        templates = [{"record_id": "test-template"}]
        userdata = {"templates": templates}
        try:
            server.dataset = self.dataset
            server.RECORDING_FILE = self.root / "raw.jsonl"
            self.dataset.arm(CONFIG)
            prediction = {
                "label": "increase",
                "distance": 0.25,
                "template_record_id": "test-template",
            }

            with patch("server.predict_gesture", return_value=prediction) as mock_predict:
                # invalid input should stop before capture or recognition.
                invalid = window()
                invalid["boot_id"] = 0

                server.on_message(
                    None,
                    userdata,
                    SimpleNamespace(payload=json.dumps(invalid).encode()),
                )

                self.assertIsNotNone(self.dataset.armed)
                self.assertIsNone(self.dataset.pending)
                mock_predict.assert_not_called()

                # valid input should be captured, saved, and sent to recognition.
                valid = window()

                server.on_message(
                    None,
                    userdata,
                    SimpleNamespace(payload=json.dumps(valid).encode()),
                )

                self.assertIsNotNone(self.dataset.pending)
                self.assertEqual(
                    json.loads(server.RECORDING_FILE.read_text())["window"],
                    valid,
                )
                mock_predict.assert_called_once_with(valid, templates, max_distance=None)
        finally:
            server.dataset, server.RECORDING_FILE = old_dataset, old_file
            server.state.clear()
            server.state.update(old_state)

    def test_http_flow_and_cross_site_rejection(self):
        original = server.dataset
        server.dataset = self.dataset
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{httpd.server_port}"

        def post(path, data, headers=None):
            request = Request(base + path, data=json.dumps(data).encode(),
                              headers={"Content-Type": "application/json", **(headers or {})})
            return urlopen(request, timeout=3)

        try:
            for path in ("/", "/dataset.js", "/api/state", "/api/dataset"):
                with urlopen(base + path, timeout=3) as response:
                    self.assertEqual(response.status, 200)
            with self.assertRaises(HTTPError) as error:
                post("/api/dataset/arm", CONFIG, {"Sec-Fetch-Site": "cross-site"})
            self.assertEqual(error.exception.code, 403)
            error.exception.close()
            with post("/api/dataset/arm", CONFIG):
                pass
            self.dataset.capture(window())
            with post("/api/dataset/review", {"action": "accept", "record_id": self.dataset.pending["record_id"]}):
                pass
            with urlopen(base + "/api/dataset", timeout=3) as response:
                self.assertEqual(json.load(response)["counts"]["train"], 1)
        finally:
            httpd.shutdown()
            thread.join()
            httpd.server_close()
            server.dataset = original


if __name__ == "__main__":
    unittest.main()
