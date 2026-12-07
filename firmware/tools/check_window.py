"""Feeds a serialized window from stdin through the server's validator.

Imports validate_window from motion_schema.py rather than restating the
rules, so the firmware is checked against the code that will actually
reject it.

AI-assisted implementation (see README).
"""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from motion_schema import validate_window  # noqa: E402

EXPECTED = {
    "device_id": "remote-a1b2c3",
    "boot_id": "0f3c91aa7b2d4e60",
    "seq": 7,
    "t0_ms": 123456,
}


def main():
    raw = sys.stdin.read().strip()
    window = json.loads(raw)
    validate_window(window)

    for key, value in EXPECTED.items():
        if window[key] != value:
            raise SystemExit(f"{key} is {window[key]!r}, expected {value!r}")

    first_row = window["samples"][0]
    checks = {
        "0.05 keeps its leading zeros": first_row[0] == 0.05,
        "-0.00001 rounds to zero without a sign": window["samples"][1][0] == 0.0
            and not str(window["samples"][1][0]).startswith("-"),
        "negative full scale survives": window["samples"][2][0] == -78.4532,
        "positive full scale survives": window["samples"][3][0] == 78.4532,
        "NaN becomes 0": window["samples"][4][0] == 0.0,
        "infinity becomes 0": window["samples"][5][0] == 0.0,
        "-0.5 keeps its sign": window["samples"][6][0] == -0.5,
        "gravity is intact on z": abs(first_row[2] - 9.8067) < 1e-4,
    }
    failures = [name for name, ok in checks.items() if not ok]
    if failures:
        raise SystemExit("Failed: " + "; ".join(failures))

    print(f"validate_window accepted the payload ({len(raw)} bytes, "
          f"{len(window['samples'])} samples)")
    for name in checks:
        print(f"  ok: {name}")


if __name__ == "__main__":
    main()
