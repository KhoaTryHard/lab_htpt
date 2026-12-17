"""Trang thai nonce va kho du lieu: kiem tra va cap nhat duoi khoa."""

import copy
import threading

from .crypto import Rejected, canonical


class ReplayWindow:
    def __init__(self, seen=()):
        self.seen = set(seen)
        self.expected = 1
        self.lock = threading.Lock()

    def accept(self, meta: dict) -> None:
        with self.lock:
            if meta["nonce"] in self.seen:
                raise Rejected("REPLAY")
            if meta["sequence"] != self.expected:
                raise Rejected("SEQUENCE")
            self.seen.add(meta["nonce"])
            self.expected += 1


class Store:
    def __init__(self):
        self.records = {}
        self.revision = 0
        self.lock = threading.Lock()

    def execute(self, payload: dict) -> dict:
        operation, key = payload.get("op"), payload.get("key")
        if operation not in ("Write", "Read"):
            return {"ok": False, "error": "INVALID_OPERATION"}
        if not isinstance(key, str) or not 1 <= len(key.encode("utf-8")) <= 256:
            return {"ok": False, "error": "INVALID_KEY"}
        if operation == "Write":
            if "value" not in payload or len(canonical(payload["value"])) > 8192:
                return {"ok": False, "error": "INVALID_VALUE"}
        with self.lock:
            if operation == "Write":
                self.revision += 1
                self.records[key] = (copy.deepcopy(payload["value"]), self.revision)
            value, revision = self.records.get(key, (None, 0))
            return {
                "ok": True,
                "found": key in self.records,
                "value": copy.deepcopy(value),
                "revision": revision,
            }
