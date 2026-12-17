"""Trace JSONL không chứa khóa; mỗi tiến trình ghi file riêng."""

import json
import threading
from datetime import UTC, datetime
from pathlib import Path


class Trace:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.lock = threading.Lock()
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, event, **details):
        if self.path:
            with (
                self.lock,
                self.path.open("a", encoding="utf-8", newline="\n") as stream,
            ):
                stream.write(
                    json.dumps(
                        {
                            "time": datetime.now(UTC).isoformat(),
                            "event": event,
                            **details,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
