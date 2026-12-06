# Written with AI assistance.
"""Shared DTW gesture recognition, labeled-record loading, and offline replay."""

import argparse
import json
from pathlib import Path
import math 

from dataset import LABELS
from motion_schema import validate_window
from urllib.request import Request, urlopen


def load_records(path, expected_split, excluded_sessions=None):
    """Return validated records, preserving their samples and metadata.

    Blank lines are ignored. Invalid records raise ValueError with a file and
    line number. Missing files raise FileNotFoundError rather than looking like
    an empty dataset. Exclusions are explicit session IDs, not name guesses.
    """
    if expected_split not in ("train", "evaluation"):
        raise ValueError("expected_split must be 'train' or 'evaluation'")

    # Copy exclusions into a set for quick membership checks. Avoid a mutable
    # default argument so separate calls cannot accidentally share exclusions.
    if isinstance(excluded_sessions, str):
        raise ValueError("Pass session IDs as a collection, not a single string")
    excluded = set(excluded_sessions) if excluded_sessions is not None else set()
    path = Path(path)
    records = []

    # JSONL has one complete JSON object per line, unlike a single JSON array.
    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError("Expected a recording object")

                for field in ("record_id", "performer_id", "session_id"):
                    value = record.get(field)
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError(f"{field} must be a nonempty string")

                # Check the type first: a malformed label could be a list,
                # which cannot be looked up in the LABELS set.
                label = record.get("label")
                if not isinstance(label, str) or label not in LABELS:
                    raise ValueError("Unknown or missing gesture label")

                # Never silently mix training and evaluation recordings.
                if record.get("split") != expected_split:
                    raise ValueError(f"Expected split {expected_split!r}")

                # Reuse the receiver's format rules: 100 rows, six axes,
                # finite numbers, expected units, and required device metadata.
                validate_window(record.get("window"))
            except (ValueError, TypeError) as error:
                raise ValueError(f"{path}:{line_number}: {error}") from error

            # Validate even excluded recordings so broken files stay visible.
            if record["session_id"] in excluded:
                continue

            # Keep the whole record, including performer/session information.
            # Idle and ordinary_movement remain available for later testing.
            records.append(record)

    return records

ACCEL_SCALE = 9.81
GYRO_SCALE = 1.0

# converts raw samples into consistent numerical representation
def preprocess_window(window):
    validate_window(window)
    processed_samples = []

    for row in window["samples"]:
        processed_row = []
        # loop over 6 values and scale factors, append each scaled val to scaled_row 
        for axis_index, value in enumerate(row):
            if axis_index < 3: 
                scaled_val = value / ACCEL_SCALE
            else:
                scaled_val = value / GYRO_SCALE
            processed_row.append(scaled_val)
        processed_samples.append(processed_row)

    return processed_samples

def dtw_distance(sequence_a, sequence_b):
    if len(sequence_a) == 0 or len(sequence_b) == 0:
        raise ValueError("Sequence length cannot be 0.")

    a_len = len(sequence_a)
    b_len = len(sequence_b)

    # create accumulated cost table 
    table = [
        [float("inf")] * (b_len + 1) 
         for _ in range(a_len + 1)
    ]
    table[0][0] = 0

    for i in range(1, a_len + 1):
        for j in range(1, b_len + 1):
            cost = sample_cost(sequence_a[i-1], sequence_b[j-1])
            # get table above/left/upper left to get the best value 
            prev_best = min(table[i-1][j], table[i][j-1], table[i-1][j-1])

            table[i][j] = cost + prev_best

    return math.sqrt(table[a_len][b_len])

def sample_cost(row_a, row_b):
    total = 0
    if len(row_a) != 6 or len(row_b) != 6:
        raise ValueError("Row must contain exactly 6 values.")

    for val_a, val_b in zip(row_a, row_b):
        diff = val_a - val_b
        total += (diff ** 2)

    return total

def build_templates(records):
    templates = []

    for record in records:
        if record["split"] != "train":
           raise ValueError

        processed_samples = preprocess_window(record["window"])

        new_temp = {
            "record_id": record['record_id'],
            "label": record['label'],
            "performer_id": record['performer_id'],
            "session_id": record['session_id'],
            "samples": processed_samples, 
        }

        templates.append(new_temp)

    if len(templates) == 0:
        raise ValueError("Training templates are required.")

    return templates

def predict_gesture(window, templates, max_distance=None):
    if max_distance is not None:
        if not math.isfinite(max_distance) or max_distance < 0:
            raise ValueError("max_distance must be finite and nonnegative")

    if len(templates) == 0:
        raise ValueError("Training templates are required.")

    processed_samples = preprocess_window(window)
    best_dist = float("inf")
    best_temp = None

    for temp in templates:
        dist = dtw_distance(processed_samples, temp["samples"])

        if dist < best_dist:
            best_dist = dist
            best_temp = temp

    if best_temp is None or not math.isfinite(best_dist):
        raise ValueError("No finite template match found")

    rejected = (
        max_distance is not None 
        and best_dist > max_distance
    )

    result = {
        "label": "unknown" if rejected else best_temp["label"],
        "distance": best_dist,
        "template_record_id": best_temp["record_id"]
    }

    return result

def prediction_to_action(label):
    if label == "increase" or label == "decrease" or label == "toggle" or label == "switch_mode":
        return label
    elif label in {"idle", "ordinary_movement", "unknown"}:
        return None
    else:
        raise ValueError("Label is unknown.")

def replay_records(records, templates, max_distance=None):
    results = []

    for record in records:
        prediction = predict_gesture(record["window"], templates, max_distance=max_distance)
        action = prediction_to_action(prediction["label"])

        new_result = {
            "record_id": record['record_id'],
            "expected_label": record["label"],
            "predicted_label": prediction["label"],
            "DTW distance": prediction["distance"],
            "template_id": prediction["template_record_id"],
            "action": action,
        }

        results.append(new_result)

    return results

def send_test_action(action):
    if action == "increase" or action == "decrease" or action == "toggle" or action == "switch_mode":
        pass
    else:
        raise ValueError("Action is unknown.")

    json_action = json.dumps({"gesture": action})
    encoded_action = json_action.encode("utf-8")

    request = Request(
        "http://127.0.0.1:8000/api/action",
        data=encoded_action,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urlopen(request, timeout=5) as response:
        result = json.load(response)

    if not isinstance(result, dict) or result.get("ok") is not True:
        raise ValueError("Server did not confirm the action")
    

    
def main():
    # Base the default path on this file, not the terminal's current folder.
    default_path = Path(__file__).resolve().parent / "data" / "dataset" / "train.jsonl"
    parser = argparse.ArgumentParser(description="Inspect labeled gesture recordings")
    parser.add_argument("--train", type=Path, default=default_path)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--replay-split", choices=("train", "evaluation"), default="evaluation")
    parser.add_argument("--exclude-session", action="append", default=[],
                        help="Session to exclude; repeat this option for more sessions")
    parser.add_argument("--send-actions", action="store_true", help="Send predicted actions to the running local server")
    parser.add_argument("--max-distance", type=float, default=None, help="Reject predictions above this DTW distance; omitted disables rejection")
    args = parser.parse_args()

    if args.max_distance is not None:
        if not math.isfinite(args.max_distance) or args.max_distance < 0:
            parser.error("--max-distance must be finite and nonnegative")

    if args.max_distance is None:
        print("Uncertain-gesture rejection disabled (no --max-distance supplied)")
    else:
        print(f"Maximum accepted DTW distance: {args.max_distance}")

    try:
        training_records = load_records(
            args.train, "train", args.exclude_session
        )
        templates = build_templates(training_records)

        replay_data = load_records(
            args.replay, args.replay_split, args.exclude_session
        )
        if not replay_data:
            raise ValueError("No replay recordings remain after session exclusions.")

        # prevent replaying recordings used to build templates 
        training_ids = {
            record["record_id"] for record in training_records
        }
        replay_ids = {
            record["record_id"] for record in replay_data
        }
        training_sessions = {
            record["session_id"] for record in training_records
        }
        replay_sessions = {
            record["session_id"] for record in replay_data
        }

        shared_ids = training_ids & replay_ids
        shared_sessions = training_sessions & replay_sessions

        if args.replay_split == "evaluation":
            if shared_ids:
               raise ValueError("Training and replay data share record IDs. Use separate recordings.")
            elif shared_sessions:
               raise ValueError( "Training and replay data share session IDs. Use separate sessions.")
        elif shared_ids or shared_sessions:
            print("WARNING: Replaying training data that overlaps the templates. Results are " \
            "a pipeline check, not independent evaluation.")
        else:
            print("Training-data replay; not recognition evaluation.")
        
        results = replay_records(replay_data, templates, max_distance=args.max_distance,)

        print(f"Training recordings: {len(training_records)}")
        print(f"Templates: {len(templates)}")
        print(f"Replay recordings: {len(replay_data)}")

        correct = sum(
            result["expected_label"] == result["predicted_label"]
            for result in results
        )

        if args.replay_split == "evaluation":
            print(f"Correct predictions: {correct}/{len(results)}")
        else: 
            print(f"Training replay matches: {correct}/{len(results)} — not evaluation accuracy")

        for result in results:
            print(json.dumps(result))

            if args.send_actions:
                action = result["action"]

                if result["action"] is None:
                    print("No action to send")
                else:
                    input(f"Press Enter to send {action}")
                    send_test_action(action)
                    print("Server accepted action")
                

    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not run replay: {error}\n")


if __name__ == "__main__":
    main()
