"""Ghi sự kiện JSONL riêng từng node, dùng làm bằng chứng kiểm chứng."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path


class Trace:
    def __init__(self, directory: Path, node: str) -> None:
        self.node = node
        self.path = directory / node / "trace.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event: str, **fields) -> None:
        record = {
            "node": self.node,
            "event": event,
            "monotonic_ns": time.monotonic_ns(),
            "utc": datetime.now(UTC).isoformat(),
            **fields,
        }
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
