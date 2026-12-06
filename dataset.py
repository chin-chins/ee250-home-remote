# Written with AI assistance.
"""Laptop-side, explicitly reviewed gesture recordings. No firmware dependencies."""
import json
import re
import threading
import time
import uuid
from pathlib import Path

LABELS = {"switch_mode", "increase", "decrease", "toggle", "idle", "ordinary_movement"}

# calculates each axis range, checks for warnings in motion window samples
def quality_report(samples):
    ranges = [max(row[i] for row in samples) - min(row[i] for row in samples)
              for i in range(6)]
    warnings = []
    if all(value < 0.001 for value in ranges):
        warnings.append("Nearly constant window: check for missing motion or a stuck sensor.")
    if all(value == 0 for row in samples for value in row):
        warnings.append("All samples are zero.")
    return {"axis_ranges": ranges, "warnings": warnings}


class Dataset:
    def __init__(self, directory):
        self.directory = Path(directory) # holds storage location
        self.lock = threading.RLock()
        self.armed = None # holds capture config for next motion window
        self.pending = None # holds most recent motion window for review 
        self.revision = 0
        self.instance_id = uuid.uuid4().hex

    def sessions(self):
        path = self.directory / "sessions.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def arm(self, payload):
        config = {}

        # field validation for performer_id, session_id, label, split 
        for key in ("performer_id", "session_id"):
            value = payload.get(key)
            if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
                raise ValueError(f"{key}: use 1–64 letters, numbers, underscores or hyphens")
            config[key] = value
        if payload.get("label") not in LABELS:
            raise ValueError("Choose a gesture, idle, or ordinary_movement label")
        if payload.get("split") not in {"train", "evaluation"}:
            raise ValueError("Choose train or evaluation")
        config.update(label=payload["label"], split=payload["split"])

        # arm next capture with provided config, make sure no other captures pending, duplocate session IDs, or conflicting performer/split assignments 
        with self.lock:
            if self.armed or self.pending:
                raise ValueError("Review or cancel the current capture first")
            sessions = self.sessions()
            identity = {k: config[k] for k in ("performer_id", "split")}
            existing = sessions.get(config["session_id"])
            if existing is not None and existing != identity:
                raise ValueError("This session already belongs to another performer or split; use a new session ID")
            
            self.directory.mkdir(parents=True, exist_ok=True)
            sessions[config["session_id"]] = identity
            temporary = self.directory / "sessions.tmp"
            temporary.write_text(json.dumps(sessions, indent=2), encoding="utf-8")
            temporary.replace(self.directory / "sessions.json")

            # arm next motion window capture with the provided config, nothing captured yet 
            self.armed = config
            self.revision += 1

    def capture(self, window):
        with self.lock:
            # if no capture is armed, ignore motion window 
            if self.armed is None:
                return
            # when armed, store motion window with unique record ID, timestamp, and quality report for review
            self.pending = {**self.armed, "record_id": uuid.uuid4().hex,
                            "received_at": time.time(), "window": window,
                            "quality": quality_report(window["samples"])}
            # reset armed state so no other motion windows captured until next arm
            self.armed = None
            self.revision += 1

    def review(self, payload):
        with self.lock:
            action = payload.get("action")
            if action == "cancel":
                self.armed = None
                self.pending = None
            elif action in {"accept", "discard"}:
                if not self.pending or payload.get("record_id") != self.pending["record_id"]:
                    raise ValueError("This capture is no longer pending; refresh and try again")
                if action == "accept":
                    # choose destination from train/eval split and append motion window to JSONL file for that split 
                    path = self.directory / (self.pending["split"] + ".jsonl")
                    with path.open("a", encoding="utf-8") as file:
                        file.write(json.dumps(self.pending, allow_nan=False) + "\n")
                self.pending = None
            else:
                raise ValueError("Unknown review action")
            self.revision += 1
    
    # reads both saved recording files, counts #  of motion windows in each, keeps 30 most recent recording sets for inspection
    def snapshot(self):
        with self.lock:
            recent = []
            counts = {}
            for split in ("train", "evaluation"):
                path = self.directory / (split + ".jsonl")
                counts[split] = 0
                if path.exists():
                    with path.open(encoding="utf-8") as file:
                        for line in file:
                            if line.strip():
                                record = json.loads(line)
                                counts[split] += 1
                                recent.append(record)
                                # Retain a bounded selection for browser inspection.
                                recent.sort(key=lambda r: r["received_at"])
                                recent = recent[-30:]
            return {"armed": self.armed, "pending": self.pending,
                    "counts": counts, "recent": recent, "sessions": self.sessions(),
                    "revision": self.revision}
