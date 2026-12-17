"""Trace chi ghi danh tinh, nonce, ma loi va revision; khong ghi khoa/value."""

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path


class Trace:
    def __init__(self, directory: Path, role: str):
        self.path = directory / role / "trace.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.role = role
        self.lock = threading.Lock()

    def event(self, event: str, **fields):
        record = {
            "time": datetime.now(UTC).isoformat(),
            "role": self.role,
            "pid": os.getpid(),
            "event": event,
            **fields,
        }
        with self.lock, self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
