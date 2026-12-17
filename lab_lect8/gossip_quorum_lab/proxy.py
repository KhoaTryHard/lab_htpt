"""Một coordinator cố định; khóa theo key duy trì thứ tự thao tác của phiên."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from .config import Config
from .model import REPLICAS, Record, key_text, newest, quorum
from .protocol import request
from .service import Node, RequestError, bounded_lock, peer_list


class Proxy(Node):
    def __init__(self, config: Config) -> None:
        super().__init__(config, "PROXY")
        self.lock = threading.Lock()
        self.keys: dict[str, threading.Lock] = {}
        self.history: dict[str, dict] = {}
        self.version = 0
        self.blocked: list[str] = []

    def collect(
        self, targets: list[str], op: str, deadline: float, **fields
    ) -> list[dict]:
        timeout = min(self.config.peer_timeout, deadline - time.monotonic())
        if timeout <= 0:
            return []
        with self.lock:
            allowed = [node for node in targets if node not in self.blocked]
        results = []
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {
                pool.submit(
                    request,
                    self.config.addresses[node],
                    {"op": op, **fields},
                    timeout,
                ): node
                for node in allowed
            }
            for future in as_completed(futures):
                node = futures[future]
                try:
                    result = future.result()
                    if result.get("ok") and result.get("node") == node:
                        results.append(result)
                    else:
                        self.trace.emit("peer_error", peer=node, op=op, result=result)
                except (OSError, ValueError) as exc:
                    self.trace.emit("peer_error", peer=node, op=op, detail=str(exc))
        return results

    def dispatch(self, message: dict) -> dict:
        op = message["op"]
        if op == "CONTROL":
            if set(message) - {"op", "request_id", "blocked"}:
                raise ValueError("unknown proxy control field")
            with self.lock:
                self.blocked = peer_list(message.get("blocked", []))
            return {"ok": True}
        if op == "STATUS":
            with self.lock:
                return {
                    "ok": True,
                    "ready": True,
                    "nr": self.config.nr,
                    "nw": self.config.nw,
                    "version": self.version,
                    "requests": len(self.history),
                }
        if op not in ("GET", "PUT", "DELETE"):
            return super().dispatch(message)
        deadline = time.monotonic() + self.config.operation_timeout
        policy = quorum(
            message.get("nr", self.config.nr), message.get("nw", self.config.nw)
        )
        if policy != (self.config.nr, self.config.nw):
            raise RequestError(
                "POLICY_MISMATCH", "start a new cluster to change quorum policy"
            )
        key = key_text(message.get("key"))
        targets = peer_list(message.get("targets", list(REPLICAS)))
        if not targets:
            raise ValueError("targets must not be empty")
        with self.lock:
            key_lock = self.keys.setdefault(key, threading.Lock())
        with bounded_lock(key_lock, deadline):
            if op == "GET":
                return self.read(key, targets, deadline)
            return self.write(message, key, targets, deadline)

    def read(self, key: str, targets: list[str], deadline: float) -> dict:
        responses = self.collect(targets, "READ", deadline, key=key)[: self.config.nr]
        if len(responses) < self.config.nr:
            return self.unavailable("read", len(responses), self.config.nr)
        record = None
        observed = {}
        for response in responses:
            raw = response["record"]
            observed[response["node"]] = raw
            if raw is not None:
                record = newest(record, Record.parse(raw))
        self.trace.emit("read_quorum", key=key, observed=observed)
        return {
            "ok": True,
            "key": key,
            "nr": self.config.nr,
            "nw": self.config.nw,
            "acknowledgements": len(responses),
            "observed": observed,
            "found": record is not None and not record.is_tombstone,
            "value": record.value if record else None,
            "record": record.wire() if record else None,
        }

    def write(
        self, message: dict, key: str, targets: list[str], deadline: float
    ) -> dict:
        deleted = message["op"] == "DELETE"
        value = None if deleted else message.get("value")
        # Hoàn tất validation trước khi cấp version hoặc ghi lịch sử.
        Record(value, 1, deleted)
        fingerprint = (message["op"], key, value, tuple(targets))
        write_id = message["request_id"]
        with self.lock:
            entry = self.history.get(write_id)
            if entry and entry["fingerprint"] != fingerprint:
                raise RequestError(
                    "REQUEST_CONFLICT", "request ID reused with different payload"
                )
            if entry is None:
                self.version += 1
                entry = {
                    "fingerprint": fingerprint,
                    "record": Record(value, self.version, deleted),
                    "selected": None,
                    "result": None,
                }
                self.history[write_id] = entry
        if entry["result"] is not None:
            return {**entry["result"], "replayed": True}
        record = entry["record"].wire()
        if entry["selected"] is None:
            votes = self.collect(
                targets, "PREPARE", deadline, key=key, record=record, write_id=write_id
            )
            if len(votes) < self.config.nw:
                return self.unavailable("vote", len(votes), self.config.nw)
            voted = {response["node"] for response in votes}
            entry["selected"] = [node for node in targets if node in voted][
                : self.config.nw
            ]
            self.trace.emit("vote_quorum", write_id=write_id, targets=entry["selected"])
        responses = self.collect(
            entry["selected"],
            "APPLY",
            deadline,
            key=key,
            record=record,
            write_id=write_id,
        )
        success = len(responses) == self.config.nw
        result = {
            "ok": success,
            "key": key,
            "nr": self.config.nr,
            "nw": self.config.nw,
            "record": record,
            "targets": entry["selected"],
            "replicas": [response["node"] for response in responses],
            "acknowledgements": len(responses),
            "required": self.config.nw,
            "uncertain": not success,
        }
        if success:
            entry["result"] = result
        else:
            result["error"] = {
                "code": "WRITE_UNCERTAIN",
                "message": "write may be applied; retry same ID and payload",
            }
        self.trace.emit("write_result", write_id=write_id, **result)
        return result

    @staticmethod
    def unavailable(phase: str, count: int, required: int) -> dict:
        return {
            "ok": False,
            "phase": phase,
            "acknowledgements": count,
            "required": required,
            "uncertain": False,
            "error": {
                "code": "QUORUM_UNAVAILABLE",
                "message": f"not enough {phase} responses",
            },
        }
