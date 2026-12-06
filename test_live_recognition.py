# Written with AI assistance.
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import server
from dataset import Dataset
from test_dataset import window


# test class 
class LiveRecognitionTests(unittest.TestCase):
    # runs before each test 
    def setUp(self):
        directory = self.enterContext(
            tempfile.TemporaryDirectory()
        )
        root = Path(directory)

        self.enterContext(
            patch.object(
                server, "RECORDING_FILE", root / "recording.jsonl"
            )
        )
        self.enterContext(
            patch.object(server, "dataset", Dataset(root / "dataset"))
        )
        self.enterContext(
            # establish starting state/restore original state 
            patch.dict(
                server.state,
                mode="music",
                volume=50,
                playing=False,
                last_recognition=None,
                last_live_action_at=None,
            )
        )

    def test_decrease(self):
        # choose what recognizer returns 
        prediction = {
            "label": "decrease",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        # run real callback with mocked prediction 
        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        # verify callback completed expeected change 
        mock_predict.assert_called_once()
        self.assertEqual(server.state["volume"], 40)
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "decrease",
                "distance": 0.25,
                "action": "decrease",
                "status": "processed",
            },
        )

    def test_toggle_starts_playback(self):
        prediction = {
            "label": "toggle",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        # run real callback with mocked prediction 
        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        # verify callback completed expeected change 
        mock_predict.assert_called_once()
        self.assertIs(server.state["playing"], True)
        self.assertEqual(server.state["volume"], 50)
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "toggle",
                "distance": 0.25,
                "action": "toggle",
                "status": "processed",
            },
        )

    def test_toggle_pauses_playback(self):
        prediction = {
            "label": "toggle",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        server.state["playing"] = True
        # run real callback with mocked prediction 
        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        # verify callback completed expeected change 
        mock_predict.assert_called_once()
        self.assertIs(server.state["playing"], False)
        self.assertEqual(server.state["volume"], 50)
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "toggle",
                "distance": 0.25,
                "action": "toggle",
                "status": "processed",
            },
        )

    def test_idle_does_not_change_outputs(self):
        prediction = {
            "label": "idle",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        # save starting output state
        output_keys = {
            "mode", "volume", "playing",
            "muted", "brightness", "light_on",
        }
        before = {key: server.state[key] for key in output_keys}

        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        # verify callback completed expeected change 
        mock_predict.assert_called_once()
        after = {key: server.state[key] for key in output_keys}
        self.assertEqual(after, before)
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "idle",
                "distance": 0.25,
                "action": None,
                "status": "no_action",
            },
        )

    def test_ordinary_movement_does_not_change_outputs(self):
        prediction = {
            "label": "ordinary_movement",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        output_keys = {
            "mode", "volume", "playing",
            "muted", "brightness", "light_on",
        }
        before = {key: server.state[key] for key in output_keys}

        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        # verify callback completed expeected change 
        mock_predict.assert_called_once()
        after = {key: server.state[key] for key in output_keys}
        self.assertEqual(after, before)
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "ordinary_movement",
                "distance": 0.25,
                "action": None,
                "status": "no_action",
            },
        )

    def test_switch_mode_music_to_light(self):
        prediction = {
            "label": "switch_mode",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        output_keys = {
            "volume", "playing",
            "muted", "brightness", "light_on",
        }
        before = {key: server.state[key] for key in output_keys}

        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        # verify callback completed expeected change 
        mock_predict.assert_called_once()
        after = {key: server.state[key] for key in output_keys}
        self.assertEqual(after, before)
        self.assertEqual(server.state["mode"], "light")
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "switch_mode",
                "distance": 0.25,
                "action": "switch_mode",
                "status": "processed",
            },
        )

    def test_switch_mode_light_to_music(self):
        prediction = {
            "label": "switch_mode",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        server.state["mode"] = "light"
        output_keys = {
            "volume", "playing",
            "muted", "brightness", "light_on",
        }
        before = {key: server.state[key] for key in output_keys}

        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        # verify callback completed expeected change 
        mock_predict.assert_called_once()
        after = {key: server.state[key] for key in output_keys}
        self.assertEqual(after, before)
        self.assertEqual(server.state["mode"], "music")
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "switch_mode",
                "distance": 0.25,
                "action": "switch_mode",
                "status": "processed",
            },
        )

    def test_light_increase_changes_only_brightness(self):
        prediction = {
            "label": "increase",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        # explicitly set starting state before callback 
        server.state.update(
            mode="light", 
            brightness=50,
            light_on=True,
            playing=True,
        )

        unchanged_keys = (
            "mode", "volume", "playing", "muted", "light_on",
        )
        before = {key: server.state[key] for key in unchanged_keys}

        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        mock_predict.assert_called_once()
        after = {key: server.state[key] for key in unchanged_keys}
        self.assertEqual(after, before)
        self.assertEqual(server.state["brightness"], 60)
        self.assertEqual(server.state["mode"], "light")
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "increase",
                "distance": 0.25,
                "action": "increase",
                "status": "processed",
            },
        )

    def test_light_decrease_changes_only_brightness(self):
        prediction = {
            "label": "decrease",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        # explicitly set starting state before callback 
        server.state.update(
            mode="light", 
            brightness=50,
            light_on=True,
            playing=True,
        )

        unchanged_keys = (
            "mode", "volume", "playing", "muted", "light_on",
        )
        before = {key: server.state[key] for key in unchanged_keys}

        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        mock_predict.assert_called_once()
        after = {key: server.state[key] for key in unchanged_keys}
        self.assertEqual(after, before)
        self.assertEqual(server.state["brightness"], 40)
        self.assertEqual(server.state["mode"], "light")
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "decrease",
                "distance": 0.25,
                "action": "decrease",
                "status": "processed",
            },
        )

    def test_light_toggle_changes_only_power(self):
        prediction = {
            "label": "toggle",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        message = SimpleNamespace(
            payload=json.dumps(window()).encode("utf-8")
        )
        userdata = {"templates": []}

        # explicitly set starting state before callback 
        server.state.update(
            mode="light", 
            brightness=50,
            light_on=True,
            playing=True,
        )

        unchanged_keys = (
            "mode", "volume", "playing", "muted", "brightness",
        )
        before = {key: server.state[key] for key in unchanged_keys}

        with patch(
            "server.predict_gesture", return_value=prediction
        ) as mock_predict:
            server.on_message(None, userdata, message)

        mock_predict.assert_called_once()
        after = {key: server.state[key] for key in unchanged_keys}
        self.assertEqual(after, before)
        self.assertEqual(server.state["light_on"], False)
        self.assertEqual(server.state["mode"], "light")
        self.assertEqual(
            server.state["last_recognition"],
            {
                "label": "toggle",
                "distance": 0.25,
                "action": "toggle",
                "status": "processed",
            },
        )

    def test_repeated_gesture_blocked_until_idle(self):
        prediction = {
            "label": "increase",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        # Distinct windows must reach recognition so this tests the gesture gate,
        # rather than returning early because of duplicate suppression.
        messages = [
            SimpleNamespace(
                payload=json.dumps({**window(), "seq": seq}).encode("utf-8")
            )
            for seq in range(3)
        ]
        userdata = {"templates": []}

        with (
            patch("server.predict_gesture", return_value=prediction) as mock_predict,
            patch("server.COOLDOWN_SECONDS", 1.0),
            patch("server.time.monotonic", return_value=0.0) as clock,
        ):  
            # first arrival: clock returns 0.0, action runs
            server.on_message(None, userdata, messages[0])
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_recognition"]["status"], "processed")
            self.assertEqual(server.state["last_live_action_at"], 0.0)

            clock.return_value = 10.0

            # second arrival: clock returns 10.0, gesture gate blocks window
            server.on_message(None, userdata, messages[1])
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_recognition"]["status"], "gesture_active")
            self.assertEqual(server.state["last_live_action_at"], 0.0)

            clock.return_value = 20.0
            # third arrival: clock returns 20.0, gesture gate blocks window
            server.on_message(None, userdata, messages[2])
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_recognition"]["status"], "gesture_active")
            self.assertEqual(server.state["last_live_action_at"], 0.0)

        self.assertEqual(mock_predict.call_count, 3)
        self.assertEqual(
            [call.args[0]["seq"] for call in mock_predict.call_args_list],
            [0, 1, 2],
        )

    def test_gate_rearms_after_two_idle_windows(self):
        labels = ["increase", "idle", "idle", "increase", "increase"]
        predictions = [
            {"label": label, "distance": 0.25} for label in labels
        ]
        messages = [
            SimpleNamespace(
                payload=json.dumps({**window(), "seq": seq}).encode("utf-8")
            )
            for seq in range(5)
        ]
        userdata = {"templates": []}

        with (
            patch("server.predict_gesture", side_effect=predictions) as mock_predict,
            patch("server.time.monotonic", return_value=0.0) as clock,
            patch("server.COOLDOWN_SECONDS", 1.0),
            patch("server.IDLE_WINDOWS_TO_REARM", 2),
        ):
            server.on_message(None, userdata, messages[0])
            gate = server.get_gesture_gate(window(), userdata)
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_recognition"]["status"], "processed")
            self.assertEqual(server.state["last_live_action_at"], 0.0)
            self.assertFalse(gate["armed"])

            # one idle window is insufficient to allow another action
            clock.return_value = 1.0
            server.on_message(None, userdata, messages[1])
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_recognition"]["status"], "no_action")
            self.assertEqual(gate["idle_count"], 1)
            self.assertFalse(gate["armed"])

            # second consecutive idle window rearms without acting
            clock.return_value = 2.0
            server.on_message(None, userdata, messages[2])
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_recognition"]["status"], "no_action")
            self.assertEqual(server.state["last_live_action_at"], 0.0)
            self.assertEqual(gate["idle_count"], 2)
            self.assertTrue(gate["armed"])

            # new deliberate gesture acts once, then disarms again
            clock.return_value = 3.0
            server.on_message(None, userdata, messages[3])
            self.assertEqual(server.state["volume"], 70)
            self.assertEqual(server.state["last_recognition"]["status"], "processed")
            self.assertEqual(server.state["last_live_action_at"], 3.0)
            self.assertEqual(gate["idle_count"], 0)
            self.assertFalse(gate["armed"])

            clock.return_value = 4.0
            server.on_message(None, userdata, messages[4])
            self.assertEqual(server.state["volume"], 70)
            self.assertEqual(server.state["last_recognition"]["status"], "gesture_active")
            self.assertEqual(server.state["last_live_action_at"], 3.0)
            self.assertFalse(gate["armed"])

        self.assertEqual(mock_predict.call_count, 5)
        self.assertEqual(
            [call.args[0]["seq"] for call in mock_predict.call_args_list],
            [0, 1, 2, 3, 4],
        )

    def _send_gate_prediction(self, userdata, seq, label, at=10.0):
        message = SimpleNamespace(
            payload=json.dumps({**window(), "seq": seq, "t0_ms": seq * 1000}).encode("utf-8")
        )
        with (
            patch("server.predict_gesture", return_value={"label": label, "distance": 0.25}),
            patch("server.time.monotonic", return_value=at),
        ):
            server.on_message(None, userdata, message)
        return server.state["last_recognition"]["status"]

    def test_cooldown_preserves_armed_gate_until_action_runs(self):
        userdata = {"templates": []}
        # A recent action can block a newly armed gate independently of its latch.
        server.state["last_live_action_at"] = 0.0
        gate = server.get_gesture_gate(window(), userdata)
        with patch("server.COOLDOWN_SECONDS", 1.0):
            self.assertEqual(self._send_gate_prediction(userdata, 0, "increase", at=0.5), "cooldown")
            self.assertEqual(server.state["volume"], 50)
            self.assertEqual(server.state["last_live_action_at"], 0.0)
            self.assertTrue(gate["armed"])

            # The exact boundary permits the action; only execution disarms.
            self.assertEqual(self._send_gate_prediction(userdata, 1, "increase", at=1.0), "processed")
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_live_action_at"], 1.0)
            self.assertFalse(gate["armed"])

    def test_non_idle_predictions_interrupt_rearming(self):
        for label, expected_status in (
            ("unknown", "rejected"),
            ("ordinary_movement", "no_action"),
            ("increase", "gesture_active"),
            ("toggle", "gesture_active"),
            ("switch_mode", "gesture_active"),
        ):
            with self.subTest(interruption=label), patch.dict(
                server.state, mode="music", volume=50, playing=False, last_live_action_at=None
            ), patch("server.IDLE_WINDOWS_TO_REARM", 2):
                userdata = {"templates": []}
                self.assertEqual(self._send_gate_prediction(userdata, 0, "increase", at=0.0), "processed")
                gate = server.get_gesture_gate(window(), userdata)
                self._send_gate_prediction(userdata, 1, "idle")
                self.assertEqual(gate["idle_count"], 1)

                self.assertEqual(self._send_gate_prediction(userdata, 2, label), expected_status)
                self.assertEqual(gate["idle_count"], 0)
                self.assertFalse(gate["armed"])
                self.assertEqual(server.state["mode"], "music")
                self.assertFalse(server.state["playing"])

                self._send_gate_prediction(userdata, 3, "idle")
                self.assertEqual(gate["idle_count"], 1)
                self.assertFalse(gate["armed"])
                self.assertEqual(self._send_gate_prediction(userdata, 4, "increase"), "gesture_active")
                self.assertEqual(server.state["volume"], 60)
                self.assertEqual(server.state["last_live_action_at"], 0.0)

                # Recovery requires a new, uninterrupted idle streak.
                self._send_gate_prediction(userdata, 5, "idle")
                self._send_gate_prediction(userdata, 6, "idle")
                self.assertTrue(gate["armed"])
                self.assertEqual(self._send_gate_prediction(userdata, 7, "increase"), "processed")
                self.assertEqual(server.state["volume"], 70)

    def test_sequence_gap_breaks_idle_streak(self):
        userdata = {"templates": []}
        with patch("server.IDLE_WINDOWS_TO_REARM", 2):
            self._send_gate_prediction(userdata, 0, "increase", at=0.0)
            gate = server.get_gesture_gate(window(), userdata)
            self._send_gate_prediction(userdata, 1, "idle")
            self.assertEqual(gate["idle_count"], 1)

            # Window 2 is missing, so window 3 begins a fresh idle streak.
            self._send_gate_prediction(userdata, 3, "idle")
            self.assertEqual(gate["idle_count"], 1)
            self.assertEqual(gate["last_seq"], 3)
            self.assertFalse(gate["armed"])
            self.assertEqual(self._send_gate_prediction(userdata, 4, "increase"), "gesture_active")
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_live_action_at"], 0.0)

            self._send_gate_prediction(userdata, 5, "idle")
            self._send_gate_prediction(userdata, 6, "idle")
            self.assertTrue(gate["armed"])
            self.assertEqual(self._send_gate_prediction(userdata, 7, "increase"), "processed")
            self.assertEqual(server.state["volume"], 70)

    def test_out_of_order_windows_cannot_rearm_or_act(self):
        userdata = {"templates": []}
        with patch("server.IDLE_WINDOWS_TO_REARM", 2):
            self._send_gate_prediction(userdata, 10, "increase", at=0.0)
            self._send_gate_prediction(userdata, 11, "idle")
            gate = server.get_gesture_gate(window(), userdata)
            before = dict(gate)

            # Previously unseen older windows reach the gate, not duplicate suppression.
            for seq, label in ((9, "idle"), (8, "toggle")):
                self.assertEqual(self._send_gate_prediction(userdata, seq, label), "out_of_order")
                self.assertEqual(gate, before)
                self.assertEqual(server.state["volume"], 60)
                self.assertFalse(server.state["playing"])
                self.assertEqual(server.state["last_live_action_at"], 0.0)

            # Ignoring delayed packets must not destroy the valid idle streak.
            self._send_gate_prediction(userdata, 12, "idle")
            self.assertTrue(gate["armed"])
            self.assertEqual(self._send_gate_prediction(userdata, 13, "increase"), "processed")
            self.assertEqual(server.state["volume"], 70)

    def test_equal_sequence_cannot_change_gate_state(self):
        # The MQTT path normally catches duplicates first; exercise the gate's own guard.
        for armed in (True, False):
            for label, action in (("idle", None), ("toggle", "toggle")):
                with self.subTest(armed=armed, label=label):
                    gate = {"armed": armed, "idle_count": 1, "last_seq": 5}
                    before = dict(gate)
                    decision = server.evaluate_gesture_gate(gate, {**window(), "seq": 5}, label, action)
                    self.assertEqual(decision, "out_of_order")
                    self.assertEqual(gate, before)


if __name__ == "__main__":
    unittest.main()
