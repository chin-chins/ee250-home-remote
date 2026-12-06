# Written with AI assistance.
"""Verify distance rejection with controlled scores and synthetic recordings."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import recognition
import server
from dataset import Dataset, LABELS
from test_dataset import CONFIG, window


def motion(accel_x=0.0):
    result = window()
    result["samples"] = [[accel_x, 0, 9.81, 0, 0, 0] for _ in range(100)]
    return result


def record(split="train", accel_x=0.0):
    return {
        "record_id": f"{split}-record", "performer_id": "person-b",
        "session_id": f"{split}-session", "label": "increase",
        "split": split, "window": motion(accel_x),
    }


class PredictionRejectionTests(unittest.TestCase):
    def setUp(self):
        self.templates = recognition.build_templates([record()])

    def test_threshold_boundaries_and_disabled_rejection(self):
        # These scores exercise the comparison; they are not calibrated limits.
        for distance, threshold, expected in [
            (0.5, 1.0, "increase"), (1.0, 1.0, "increase"),
            (1.5, 1.0, "unknown"), (1.5, None, "increase"),
            (0.0, 0.0, "increase"), (0.001, 0.0, "unknown"),
        ]:
            with self.subTest(distance=distance, threshold=threshold):
                with patch.object(recognition, "dtw_distance", return_value=distance):
                    result = recognition.predict_gesture(
                        motion(), self.templates, max_distance=threshold,
                    )
                self.assertEqual(result["label"], expected)
                self.assertEqual(result["distance"], distance)
                self.assertEqual(result["template_record_id"], "train-record")

    def test_invalid_thresholds_raise_value_error(self):
        for threshold in [-1.0, float("nan"), float("inf"), -float("inf")]:
            with self.subTest(threshold=threshold):
                with self.assertRaisesRegex(ValueError, "finite and nonnegative"):
                    recognition.predict_gesture(
                        motion(), self.templates, max_distance=threshold,
                    )

    def test_real_dtw_self_match_and_distant_window(self):
        same = recognition.predict_gesture(motion(), self.templates, max_distance=1.0)
        distant = recognition.predict_gesture(
            motion(accel_x=9.81), self.templates, max_distance=1.0,
        )
        self.assertEqual(same["label"], "increase")
        self.assertEqual(same["distance"], 0.0)
        self.assertEqual(distant["label"], "unknown")
        self.assertAlmostEqual(distant["distance"], 10.0)

    def test_rejection_uses_the_nearest_template(self):
        templates = self.templates + recognition.build_templates([
            {**record(), "record_id": "closer-template", "label": "toggle"},
        ])
        with patch.object(recognition, "dtw_distance", side_effect=[2.0, 0.5]):
            result = recognition.predict_gesture(motion(), templates, max_distance=1.0)
        self.assertEqual(result["label"], "toggle")
        self.assertEqual(result["template_record_id"], "closer-template")

    def test_unknown_and_background_labels_request_no_action(self):
        for label in ["unknown", "idle", "ordinary_movement"]:
            with self.subTest(label=label):
                self.assertIsNone(recognition.prediction_to_action(label))
        self.assertNotIn("unknown", LABELS)

    def test_replay_applies_threshold_and_preserves_diagnostics(self):
        rejected = recognition.replay_records(
            [record("evaluation", accel_x=9.81)], self.templates, max_distance=1.0,
        )[0]
        accepted = recognition.replay_records(
            [record("evaluation", accel_x=9.81)], self.templates,
        )[0]
        self.assertEqual(rejected["expected_label"], "increase")
        self.assertEqual(rejected["predicted_label"], "unknown")
        self.assertIsNone(rejected["action"])
        self.assertEqual(rejected["template_id"], "train-record")
        self.assertAlmostEqual(rejected["DTW distance"], 10.0)
        self.assertEqual(accepted["action"], "increase")


class LiveRejectionTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dataset = Dataset(root / "dataset")
        self.enterContext(patch.object(server, "dataset", self.dataset))
        self.enterContext(patch.object(server, "RECORDING_FILE", root / "raw.jsonl"))
        self.enterContext(patch.dict(
            server.state, mode="music", volume=50, playing=False, muted=False,
            brightness=50, light_on=False, last_gesture=None,
            last_live_action_at=12.5, last_recognition=None,
            motion_windows=0, recorded_windows=0, invalid_messages=0,
        ))
        self.userdata = {
            "templates": recognition.build_templates([record()]),
            "record_only": False, "max_distance": 1.0,
        }

    def test_rejected_window_is_recorded_without_action_or_cooldown_change(self):
        self.dataset.arm(CONFIG)
        msg = motion(accel_x=9.81)
        keys = ["mode", "volume", "playing", "muted", "brightness", "light_on",
                "last_gesture", "last_live_action_at"]
        before = {key: server.state[key] for key in keys}
        with (
            patch.object(server, "apply_action") as apply,
            patch.object(server.time, "monotonic") as clock,
        ):
            server.on_message(None, self.userdata, SimpleNamespace(payload=json.dumps(msg).encode()))
        apply.assert_not_called()
        clock.assert_not_called()
        self.assertEqual({key: server.state[key] for key in keys}, before)
        self.assertEqual(server.state["last_recognition"], {
            "label": "unknown", "distance": 10.0,
            "action": None, "status": "rejected",
        })
        self.assertEqual(server.state["recorded_windows"], 1)
        self.assertEqual(server.state["invalid_messages"], 0)
        self.assertEqual(json.loads(server.RECORDING_FILE.read_text())["window"], msg)
        self.assertEqual(self.dataset.snapshot()["pending"]["window"], msg)

    def test_record_only_skips_recognition_even_with_threshold(self):
        self.userdata["record_only"] = True
        with patch.object(server, "predict_gesture") as predict:
            server.on_message(
                None, self.userdata,
                SimpleNamespace(payload=json.dumps(motion()).encode()),
            )
        predict.assert_not_called()
        self.assertEqual(server.state["recorded_windows"], 1)
        self.assertIsNone(server.state["last_recognition"])


class ThresholdCommandLineTests(unittest.TestCase):
    def test_server_passes_configured_or_disabled_threshold_to_mqtt(self):
        for threshold in [None, 1.0]:
            with self.subTest(threshold=threshold):
                args = ["server.py"]
                if threshold is not None:
                    args += ["--max-distance", str(threshold)]
                client = Mock()
                http = Mock()
                http.serve_forever.side_effect = KeyboardInterrupt
                with (
                    patch("sys.argv", args),
                    patch.dict(server.state),
                    patch.object(server, "load_records", return_value=[record()]),
                    patch.object(server.mqtt, "Client", return_value=client),
                    patch.object(server, "ThreadingHTTPServer", return_value=http),
                    contextlib.redirect_stdout(io.StringIO()) as output,
                ):
                    server.main()
                    self.assertTrue(server.state["recognition_enabled"])
                userdata = client.user_data_set.call_args.args[0]
                self.assertEqual(userdata["max_distance"], threshold)
                self.assertFalse(userdata["record_only"])
                self.assertTrue(userdata["templates"])
                expected = "rejection disabled" if threshold is None else "DTW distance: 1.0"
                self.assertIn(expected, output.getvalue())

    def test_both_commands_reject_invalid_thresholds_before_loading_data(self):
        for module in [server, recognition]:
            for value in ["-1", "nan", "inf", "-inf"]:
                with self.subTest(command=module.__name__, value=value):
                    args = [module.__name__, f"--max-distance={value}"]
                    if module is recognition:
                        args += ["--replay", "unused.jsonl"]
                    with (
                        patch("sys.argv", args),
                        patch.object(module, "load_records") as load,
                        contextlib.redirect_stderr(io.StringIO()),
                    ):
                        with self.assertRaises(SystemExit) as raised:
                            module.main()
                    self.assertEqual(raised.exception.code, 2)
                    load.assert_not_called()

    def test_rejected_replay_neither_prompts_nor_sends(self):
        with tempfile.TemporaryDirectory() as directory:
            train = Path(directory) / "train.jsonl"
            evaluation = Path(directory) / "evaluation.jsonl"
            train.write_text(json.dumps(record()) + "\n", encoding="utf-8")
            evaluation.write_text(
                json.dumps(record("evaluation", accel_x=9.81)) + "\n", encoding="utf-8",
            )
            args = ["recognition.py", "--train", str(train), "--replay", str(evaluation),
                    "--max-distance", "1", "--send-actions"]
            output = io.StringIO()
            with (
                patch("sys.argv", args),
                patch("builtins.input") as prompt,
                patch.object(recognition, "send_test_action") as send,
                contextlib.redirect_stdout(output),
            ):
                recognition.main()
            prompt.assert_not_called()
            send.assert_not_called()
            self.assertIn('"predicted_label": "unknown"', output.getvalue())


if __name__ == "__main__":
    unittest.main()
