"""Ghi trace sau khi request thực sự được xử lý, không lưu Authorization."""

import json
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from threading import Lock


class Trace:
    def __init__(self, path: Path | None = None):
        self.path = path
        self.lock = Lock()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, *, method, path, status, request_id, authenticated, message):
        prefix = f"[HTTP {method} {path}] -> "
        if (
            status == 200
            and method == "POST"
            and path.rsplit("/", 1)[-1] in {"pay", "cancel", "ship"}
        ):
            console = prefix + "JWT Validated | " + message
        else:
            console = prefix + f"{status} {HTTPStatus(status).phrase} | " + message
        event = {
            "time": datetime.now(UTC).isoformat(),
            "request_id": request_id,
            "method": method,
            "path": path,
            "status": status,
            "jwt_validated": authenticated,
            "message": message,
            "console": console,
        }
        with self.lock:
            if self.path:
                with self.path.open("a", encoding="utf-8", newline="\n") as stream:
                    stream.write(json.dumps(event, ensure_ascii=False) + "\n")
            print(console, flush=True)
        return event
