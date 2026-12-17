"""Replica sở hữu store riêng; thread nền thực hiện push-pull mỗi hai giây."""

import random
import threading
import time

from .config import Config
from .model import REPLICAS, Record, key_text, newest
from .protocol import request
from .service import Node, RequestError, bounded_lock, delay_seconds, peer_list


class Replica(Node):
    def __init__(self, config: Config, node: str) -> None:
        super().__init__(config, node)
        self.lock = threading.RLock()
        self.sync_lock = threading.Lock()
        self.store: dict[str, Record] = {}
        self.votes: dict[str, tuple[str, Record]] = {}
        self.gossip_enabled = config.gossip
        self.blocked: list[str] = []
        self.ack_delay = self.read_delay = 0.0
        self.background: threading.Thread | None = None

    def start_background(self) -> None:
        self.background = threading.Thread(target=self.gossip_loop, name="gossip")
        self.background.start()

    def stop_background(self) -> None:
        if self.background:
            self.background.join()

    def gossip_loop(self) -> None:
        while not self.stopped.wait(self.config.gossip_interval):
            with self.lock:
                enabled = self.gossip_enabled
            if not enabled:
                continue
            peer = random.choice([node for node in REPLICAS if node != self.node])
            self.trace.emit(
                "gossip_tick", peer=peer, interval=self.config.gossip_interval
            )
            try:
                self.sync(peer)
            except (OSError, ValueError, TimeoutError) as exc:
                self.trace.emit("gossip_error", peer=peer, detail=str(exc))

    def merge(self, key: str, incoming: Record) -> Record:
        # Caller giữ self.lock: kiểm tra và cập nhật là một bước nguyên tử.
        old = self.store.get(key)
        result = newest(old, incoming)
        self.store[key] = result
        if result != old:
            self.trace.emit("merge", key=key, record=result.wire())
        return result

    def control(self, message: dict) -> dict:
        allowed = {"op", "request_id", "gossip", "blocked", "ack_delay", "read_delay"}
        if set(message) - allowed:
            raise ValueError("unknown control field")
        with self.lock:
            if "gossip" in message:
                if type(message["gossip"]) is not bool:
                    raise ValueError("gossip must be boolean")
                self.gossip_enabled = message["gossip"]
            if "blocked" in message:
                self.blocked = peer_list(message["blocked"])
            for name in ("ack_delay", "read_delay"):
                if name in message:
                    setattr(self, name, delay_seconds(message[name]))
        return {"ok": True}

    def dispatch(self, message: dict) -> dict:
        op = message["op"]
        if op == "CONTROL":
            return self.control(message)
        if op == "STATUS":
            with self.lock:
                return {
                    "ok": True,
                    "ready": True,
                    "store": {k: v.wire() for k, v in self.store.items()},
                    "gossip": self.gossip_enabled,
                    "gossip_interval": self.config.gossip_interval,
                }
        if op == "GOSSIP":
            return {"ok": True, **self.sync(message.get("peer"))}
        if op in ("PREPARE", "APPLY", "READ"):
            return self.quorum_request(message)
        if op in ("DIGEST", "FETCH", "MERGE"):
            return self.gossip_request(message)
        return super().dispatch(message)

    def quorum_request(self, message: dict) -> dict:
        key = key_text(message.get("key"))
        op = message["op"]
        if op == "READ":
            with self.lock:
                delay = self.read_delay
            self.stopped.wait(delay)
            with self.lock:
                record = self.store.get(key)
                return {"ok": True, "record": record.wire() if record else None}
        record = Record.parse(message.get("record"))
        write_id = message.get("write_id")
        if not isinstance(write_id, str) or not 1 <= len(write_id) <= 128:
            raise ValueError("invalid write_id")
        with self.lock:
            old_vote = self.votes.get(write_id)
            if old_vote and old_vote != (key, record):
                raise ValueError("REQUEST_CONFLICT: vote reused with different data")
            if op == "PREPARE":
                self.votes[write_id] = (key, record)
                self.trace.emit(
                    "vote", write_id=write_id, key=key, version=record.version_number
                )
                return {"ok": True, "vote": True}
            if old_vote != (key, record):
                raise ValueError("APPLY requires a matching PREPARE vote")
            current = self.merge(key, record)
            if current != record:
                raise RequestError("WRITE_SUPERSEDED", "a newer record already exists")
            delay = self.ack_delay
        self.stopped.wait(delay)
        self.trace.emit(
            "write_ack", write_id=write_id, key=key, version=record.version_number
        )
        return {"ok": True, "record": record.wire()}

    def gossip_request(self, message: dict) -> dict:
        source = message.get("source")
        if source not in REPLICAS or source == self.node:
            raise ValueError("invalid gossip source")
        with self.lock:
            if source in self.blocked:
                raise RequestError("PEER_BLOCKED", "gossip link is blocked")
            if message["op"] == "DIGEST":
                after = message.get("after", "")
                if not isinstance(after, str):
                    raise ValueError("after must be a string")
                keys = sorted(k for k in self.store if k > after)
                batch = keys[: self.config.batch_size]
                return {
                    "ok": True,
                    "versions": {k: self.store[k].version_number for k in batch},
                    "next": batch[-1] if len(keys) > len(batch) else None,
                }
            if message["op"] == "FETCH":
                keys = message.get("keys")
                if not isinstance(keys, list) or len(keys) > 32:
                    raise ValueError("FETCH requires at most 32 keys")
                for key in keys:
                    key_text(key)
                return {
                    "ok": True,
                    "records": {
                        k: self.store[k].wire() for k in keys if k in self.store
                    },
                }
            raw = message.get("records")
            if not isinstance(raw, dict) or len(raw) > 32:
                raise ValueError("MERGE requires at most 32 records")
            records = {key_text(k): Record.parse(v) for k, v in raw.items()}
            for key, record in records.items():
                newest(self.store.get(key), record)
            for key, record in records.items():
                self.merge(key, record)
            return {"ok": True, "merged": list(records)}

    def sync(self, peer: object) -> dict:
        if peer not in REPLICAS or peer == self.node:
            raise ValueError("peer must be another replica")
        deadline = time.monotonic() + self.config.operation_timeout
        with bounded_lock(self.sync_lock, deadline):

            def call(op: str, **fields) -> dict:
                with self.lock:
                    if peer in self.blocked:
                        raise RequestError("PEER_BLOCKED", "gossip link is blocked")
                remaining = deadline - time.monotonic()
                if remaining <= 0 or self.stopped.is_set():
                    raise TimeoutError("gossip deadline exceeded")
                result = request(
                    self.config.addresses[peer],
                    {"op": op, "source": self.node, **fields},
                    min(remaining, self.config.peer_timeout),
                )
                if not result.get("ok"):
                    raise ValueError(str(result.get("error")))
                return result

            versions, after = {}, ""
            while True:
                page = call("DIGEST", after=after)
                versions.update(page["versions"])
                after = page["next"]
                if after is None:
                    break
            with self.lock:
                local = dict(self.store)
            pull = [
                k
                for k, v in versions.items()
                if k not in local or v > local[k].version_number
            ]
            push = [
                k for k, v in local.items() if v.version_number > versions.get(k, 0)
            ]
            for start in range(0, len(pull), self.config.batch_size):
                records = call(
                    "FETCH", keys=pull[start : start + self.config.batch_size]
                )["records"]
                with self.lock:
                    for key, raw in records.items():
                        self.merge(key_text(key), Record.parse(raw))
            for start in range(0, len(push), self.config.batch_size):
                call(
                    "MERGE",
                    records={
                        k: local[k].wire()
                        for k in push[start : start + self.config.batch_size]
                    },
                )
            self.trace.emit("gossip_complete", peer=peer, pulled=pull, pushed=push)
            return {"peer": peer, "pulled": pull, "pushed": push}
