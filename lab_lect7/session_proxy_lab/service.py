"""Server replica/proxy thật; mỗi tiến trình chạy một event loop asyncio.

Proxy giữ session, replica giữ dữ liệu. Chỉ giao tiếp TCP giữa các node.
"""

import asyncio
import contextlib
import uuid

from .config import Config
from .model import (
    MODES,
    REPLICAS,
    Session,
    Store,
    Vector,
    Write,
    dominates,
    identifier,
    merge,
    same_json,
    vector,
)
from .protocol import MAX_FRAME, ProtocolError, encode, read_message, request
from .trace import Trace

MAX_VALUE_BYTES = 8 * 1024


def _validate_value(value) -> None:
    if len(encode({"value": value})) > MAX_VALUE_BYTES:
        raise ValueError("Value exceeds 8 KiB")


class Node:
    def __init__(self, config: Config, node: str) -> None:
        self.config = config
        self.node = node
        self.trace = Trace(config.output, node)
        self.stopped = asyncio.Event()

    async def rpc(
        self, node: str, op: str, *, timeout: float | None = None, **fields
    ) -> dict:
        reply = await request(
            self.config.addresses[node],
            {"op": op, "request_id": uuid.uuid4().hex, **fields},
            timeout or self.config.peer_timeout,
        )
        if reply.get("node") != node or reply.get("ok") is not True:
            raise ProtocolError(f"{node}: {reply.get('error', 'Invalid response')}")
        return {
            key: value
            for key, value in reply.items()
            if key not in ("ok", "node", "request_id")
        }

    async def dispatch(self, message: dict) -> dict:
        if message["op"] == "PING":
            return {"ready": True}
        if message["op"] == "STOP":
            self.stopped.set()
            return {"stopping": True}
        raise ValueError("Unknown operation")

    async def handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        request_id = None
        try:
            message = await asyncio.wait_for(read_message(reader), 3.0)
            request_id = identifier(message.get("request_id"), "request_id")
            identifier(message.get("op"), "op")
            result = await self.dispatch(message)
            response = {
                "ok": True,
                "node": self.node,
                "request_id": request_id,
                **result,
            }
        except (ValueError, TypeError, KeyError) as exc:
            response = {
                "ok": False,
                "node": self.node,
                "request_id": request_id,
                "error": {"code": "REQUEST_ERROR", "message": str(exc)},
            }
        except (OSError, TimeoutError) as exc:
            response = {
                "ok": False,
                "node": self.node,
                "request_id": request_id,
                "error": {"code": "RPC_UNAVAILABLE", "message": str(exc)},
            }
        except asyncio.CancelledError:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()
            raise
        try:
            writer.write(encode(response))
            await writer.drain()
        except (OSError, ValueError) as exc:
            self.trace.emit("response_failed", request_id=request_id, error=str(exc))
        finally:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()

    async def run(self) -> None:
        handlers = set()

        async def connected(reader, writer) -> None:
            task = asyncio.current_task()
            handlers.add(task)
            try:
                await self.handle(reader, writer)
            finally:
                handlers.discard(task)

        server = await asyncio.start_server(
            connected,
            *self.config.addresses[self.node],
            limit=MAX_FRAME,
        )
        worker = asyncio.create_task(self.background())
        self.trace.emit("ready", address=self.config.addresses[self.node])
        try:
            async with server:
                await self.stopped.wait()
        finally:
            worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker
            if handlers:
                _, pending = await asyncio.wait(handlers, timeout=0.3)
                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)
            self.trace.emit("stopped")

    async def background(self) -> None:
        await self.stopped.wait()


class Replica(Node):
    def __init__(self, config: Config, node: str) -> None:
        super().__init__(config, node)
        self.store = Store(node)
        self.sync_lock = asyncio.Lock()

    async def dispatch(self, message: dict) -> dict:
        op = message["op"]
        if op == "STATUS":
            return {
                "vector": list(self.store.clock),
                "pending": len(self.store.pending),
                "records": {k: v.to_dict() for k, v in self.store.records.items()},
            }
        if op == "WRITE":
            version = message.get("version")
            if type(version) is not int or version <= 0:
                raise ValueError("Logical version must be a positive integer")
            fields = {
                name: identifier(message.get(name), name)
                for name in ("session", "request_id", "key")
            }
            value = message["value"]
            _validate_value(value)
            item = self.store.write(version=version, value=value, **fields)
            self.trace.emit("write_ack", write=item.to_dict(), vector=self.store.clock)
            return {"write": item.to_dict(), "vector": list(self.store.clock)}
        if op == "CHECK_READ":
            key = identifier(message.get("key"), "key")
            required = vector(message.get("required"))
            result = self.store.read(key, required)
            self.trace.emit(
                "checked_read",
                request_id=message["request_id"],
                key=key,
                required=required,
                ready=result["ready"],
                vector=result["vector"],
            )
            return result
        if op == "FETCH":
            clock = vector(message.get("vector"))
            items = self.store.missing_since(clock, self.config.batch_size)
            batch, size = [], 0
            for item in items:
                raw = item.to_dict()
                size += len(encode(raw))
                if size > MAX_FRAME // 2:
                    break
                batch.append(raw)
            return {"writes": batch, "vector": list(self.store.clock)}
        if op == "APPLY":
            raw = message.get("writes")
            if not isinstance(raw, list):
                raise ValueError("writes must be a list")
            items = [Write.from_dict(x) for x in raw]
            applied = self.store.apply(items)
            self.trace.emit(
                "write_set_applied",
                ids=[[w.origin, w.sequence] for w in applied],
                vector=self.store.clock,
            )
            return {
                "vector": list(self.store.clock),
                "applied": [[w.origin, w.sequence] for w in applied],
            }
        if op == "REPLICATE":
            await self.sync_once()
            return {"vector": list(self.store.clock)}
        return await super().dispatch(message)

    async def sync_once(self) -> None:
        async with self.sync_lock:
            for peer in REPLICAS:
                if peer == self.node:
                    continue
                try:
                    reply = await self.rpc(peer, "FETCH", vector=list(self.store.clock))
                    applied = self.store.apply(
                        [Write.from_dict(w) for w in reply["writes"]]
                    )
                    if applied:
                        self.trace.emit(
                            "background_applied",
                            source=peer,
                            ids=[[w.origin, w.sequence] for w in applied],
                            vector=self.store.clock,
                        )
                except (OSError, TimeoutError, ValueError, KeyError) as exc:
                    self.trace.emit("sync_unavailable", peer=peer, error=str(exc))

    async def background(self) -> None:
        if not self.config.replication:
            return
        while not self.stopped.is_set():
            # Trì hoãn propagation thật; READ/WRITE khác vẫn được xử lý trong lúc chờ.
            await asyncio.sleep(
                self.config.sync_interval + self.config.replication_delay
            )
            await self.sync_once()


class Proxy(Node):
    def __init__(self, config: Config) -> None:
        super().__init__(config, "PROXY")
        self.sessions: dict[str, Session] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.version = 0
        self.write_attempts: dict[tuple[str, str], dict] = {}

    async def dispatch(self, message: dict) -> dict:
        op = message["op"]
        if op == "STATUS":
            return {"sessions": {k: s.to_dict() for k, s in self.sessions.items()}}
        if op not in ("SESSION", "READ", "WRITE"):
            return await super().dispatch(message)
        name = identifier(message.get("session"), "session")
        async with self.locks.setdefault(name, asyncio.Lock()):
            mode = message.get("guarantees", "both")
            if mode not in MODES:
                raise ValueError(f"guarantees must be one of {MODES}")
            session = self.sessions.setdefault(name, Session(mode))
            if op == "SESSION":
                if "guarantees" in message and mode != session.guarantees:
                    raise ValueError("Existing session guarantees cannot be changed")
                return {"session": name, **session.to_dict()}
            target = message.get("server")
            if target not in REPLICAS:
                raise ValueError("server must be S1, S2 or S3")
            identifier(message.get("key"), "key")
            before = session.to_dict()
            if op == "WRITE":
                result = await self.write(message, session)
            else:
                result = await self.read(message, session)
            return {
                "session": name,
                "server": target,
                "session_before": before,
                **session.to_dict(),
                **result,
            }

    async def write(self, message: dict, session: Session) -> dict:
        attempt_key = (message["session"], message["request_id"])
        payload = {
            k: message[k] for k in ("session", "request_id", "server", "key", "value")
        }
        old = self.write_attempts.get(attempt_key)
        if old and not same_json({k: old[k] for k in payload}, payload):
            raise ValueError("Request ID reused with a different write or target")
        if old is None:
            _validate_value(payload["value"])
            self.version += 1
            old = {**payload, "version": self.version}
            self.write_attempts[attempt_key] = old
        try:
            reply = await self.rpc(message["server"], "WRITE", **old)
        except (OSError, TimeoutError) as exc:
            self.trace.emit(
                "write_unconfirmed",
                request_id=message["request_id"],
                server=message["server"],
                error=str(exc),
            )
            return {
                "ok": False,
                "error": {
                    "code": "WRITE_UNCONFIRMED",
                    "message": "Retry the same request ID and target; write may have applied",
                },
            }
        item = Write.from_dict(reply["write"])
        session.v_write = merge(session.v_write, item.dot)
        self.trace.emit(
            "write_ack",
            request_id=message["request_id"],
            server=message["server"],
            write=item.to_dict(),
            **session.to_dict(),
        )
        return {"write": item.to_dict(), "vector": reply["vector"]}

    async def read(self, message: dict, session: Session) -> dict:
        recovery = message.get("recovery", "fetch")
        if recovery not in ("fetch", "wait"):
            raise ValueError("recovery must be fetch or wait")
        target, key = message["server"], message["key"]
        required = session.required()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.config.operation_timeout
        fetched, before, current = [], None, None
        stalled = False
        while (remaining := deadline - loop.time()) > 0:
            try:
                checked = await self.rpc(
                    target,
                    "CHECK_READ",
                    key=key,
                    required=list(required),
                    timeout=min(self.config.peer_timeout, remaining),
                )
            except OSError as exc:
                # Lượt cuối có thể bị cắt ngắn bởi deadline chung của READ.
                # ConnectionRefusedError vẫn là lỗi replica, kể cả sát hạn.
                if (
                    isinstance(exc, TimeoutError)
                    and remaining <= self.config.peer_timeout
                ):
                    break
                return {
                    "ok": False,
                    "error": {"code": "REPLICA_UNAVAILABLE", "message": str(exc)},
                }
            if loop.time() >= deadline:
                break
            current = vector(checked["vector"])
            if before is None:
                before = current
            if checked["ready"]:
                if not dominates(current, required):
                    raise ProtocolError(
                        "Replica returned ready with an insufficient vector"
                    )
                session.v_read = merge(session.v_read, current)
                result = {
                    "vector_before": list(before),
                    "required": list(required),
                    "fetched": fetched,
                    **checked,
                }
                self.trace.emit(
                    "read_success",
                    request_id=message["request_id"],
                    server=target,
                    key=key,
                    **result,
                    **session.to_dict(),
                )
                return result
            if not stalled:
                self.trace.emit(
                    "session_stall",
                    request_id=message["request_id"],
                    server=target,
                    vector=current,
                    required=required,
                    recovery=recovery,
                )
                stalled = True
            if recovery == "fetch":
                current = await self.fetch_missing(
                    target, current, required, deadline, fetched, message["request_id"]
                )
            await asyncio.sleep(
                min(self.config.sync_interval, max(0, deadline - loop.time()))
            )
        self.trace.emit(
            "session_timeout",
            request_id=message["request_id"],
            server=target,
            vector=current,
            required=required,
        )
        return {
            "ok": False,
            "required": list(required),
            "vector": list(current) if current else None,
            "fetched": fetched,
            "error": {
                "code": "SESSION_NOT_READY",
                "message": "Replica cannot satisfy session history before deadline",
            },
        }

    async def fetch_missing(
        self,
        target: str,
        current: Vector,
        required: Vector,
        deadline: float,
        fetched: list[dict],
        operation_id: str,
    ) -> Vector:
        for peer in REPLICAS:
            if peer == target or dominates(current, required):
                continue
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                break
            try:
                reply = await self.rpc(
                    peer,
                    "FETCH",
                    vector=list(current),
                    timeout=min(self.config.peer_timeout, remaining),
                )
                writes = reply["writes"]
                if not writes:
                    continue
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    break
                applied = await self.rpc(
                    target,
                    "APPLY",
                    writes=writes,
                    timeout=min(self.config.peer_timeout, remaining),
                )
                current = vector(applied["vector"])
                evidence = {"source": peer, "target": target, "ids": applied["applied"]}
                fetched.append(evidence)
                self.trace.emit(
                    "write_set_fetched",
                    request_id=operation_id,
                    vector=current,
                    **evidence,
                )
            except (OSError, TimeoutError, ValueError, KeyError) as exc:
                self.trace.emit(
                    "fetch_unavailable", peer=peer, target=target, error=str(exc)
                )
        return current
