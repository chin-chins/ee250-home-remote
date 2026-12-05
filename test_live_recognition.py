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
                "action": "decrease"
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
                "action": "toggle"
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
                "action": "toggle"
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
            },
        )
        

if __name__ == "__main__":
    unittest.main()