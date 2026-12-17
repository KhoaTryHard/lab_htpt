"""Trace JSONL có khóa để các thread không ghi xen dòng."""

import json
import threading
import time
from pathlib import Path


class Trace:
    def __init__(self, root: Path, node: str) -> None:
        directory = root / node
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "trace.jsonl"
        self.node = node
        self.lock = threading.Lock()

    def emit(self, event: str, **fields) -> None:
        line = json.dumps(
            {
                "time": time.time(),
                "monotonic": time.monotonic(),
                "node": self.node,
                "event": event,
                **fields,
            },
            ensure_ascii=True,
        )
        with self.lock, self.path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
