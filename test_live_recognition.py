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

    def test_cooldown_skips_action_until_interval_expires(self):
        prediction = {
            "label": "increase",
            "distance": 0.25,
            "template_record_id": "test-template",
        }
        # distinct windows must reach recognition so this tests cooldown,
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
            patch("server.time.monotonic", side_effect=[0.0, 0.5, 1.0]),
        ):  
            # first arrival: clock returns 0.0, action runs
            server.on_message(None, userdata, messages[0])
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_recognition"]["status"], "processed")
            self.assertEqual(server.state["last_live_action_at"], 0.0)

            # second arrival: clock returns 0.5, cooldown skips action
            server.on_message(None, userdata, messages[1])
            self.assertEqual(server.state["volume"], 60)
            self.assertEqual(server.state["last_recognition"]["status"], "cooldown")
            self.assertEqual(server.state["last_live_action_at"], 0.0)

            # third arrival: clock returns 1.0, cooldown expired
            server.on_message(None, userdata, messages[2])
            self.assertEqual(server.state["volume"], 70)
            self.assertEqual(server.state["last_recognition"]["status"], "processed")
            self.assertEqual(server.state["last_live_action_at"], 1.0)

        self.assertEqual(mock_predict.call_count, 3)
        self.assertEqual(
            [call.args[0]["seq"] for call in mock_predict.call_args_list],
            [0, 1, 2],
        )

if __name__ == "__main__":
    unittest.main()
