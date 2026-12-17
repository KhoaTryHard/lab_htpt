"""Trace mỗi tiến trình; request_id nối sự kiện client và server."""

import json
import os
import sys
import threading
import time
from pathlib import Path


class Trace:
    def __init__(self, directory: Path, role: str, verbose=False):
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{role}.jsonl"
        self.role = role
        self.verbose = verbose
        self.lock = threading.Lock()

    def record(self, event: str, **fields):
        row = {
            "time_ns": time.time_ns(),
            "pid": os.getpid(),
            "role": self.role,
            "event": event,
            **fields,
        }
        with self.lock:
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            if self.verbose:
                print(
                    f"[{self.role}] {event} " + json.dumps(fields, ensure_ascii=False),
                    file=sys.stderr,
                    flush=True,
                )
