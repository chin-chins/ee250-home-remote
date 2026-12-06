# Written with AI assistance.
import math 

def validate_window(msg):
    if not isinstance(msg, dict):
        raise ValueError("Expected a motion-window object")
    if type(msg.get("schema_version")) is not int:
        raise ValueError("Expected schema_version to be an integer")
    if msg["schema_version"] != 1:
        raise ValueError("Expected schema_version 1")
    
    for key in ("device_id", "boot_id"):
        if not isinstance(msg.get(key), str) or not msg[key] or len(msg[key]) > 64:
            raise ValueError(f"Invalid {key}")
    for key in ("seq", "t0_ms"):
        if type(msg.get(key)) is not int or msg[key] < 0:
            raise ValueError(f"Invalid {key}")
    if msg.get("sample_rate_hz") != 50 or msg.get("units") != {"accel": "m/s^2", "gyro": "rad/s"}:
        raise ValueError("Expected 50 Hz and SI units")
    
    samples = msg.get("samples")
    if not isinstance(samples, list) or len(samples) != 100:
        raise ValueError("Expected exactly 100 samples")
    for row in samples:
        if not isinstance(row, list) or len(row) != 6:
            raise ValueError("Expected six axes per sample")
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in row):
            raise ValueError("Samples must contain finite numbers")