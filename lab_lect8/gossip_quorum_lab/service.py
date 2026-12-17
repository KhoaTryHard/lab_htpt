"""TCP server và điều khiển vòng đời chung cho proxy/replica."""

import socket
import socketserver
import sys
import threading
import time
from contextlib import contextmanager

from .config import Config
from .protocol import ProtocolError, encode, receive
from .trace import Trace


class RequestError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@contextmanager
def bounded_lock(lock: threading.Lock, deadline: float):
    remaining = deadline - time.monotonic()
    if remaining <= 0 or not lock.acquire(timeout=remaining):
        raise RequestError(
            "OPERATION_TIMEOUT", "deadline exceeded waiting for operation lock"
        )
    try:
        yield
    finally:
        lock.release()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = False
    request_queue_size = 64

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        node = self.server.node
        self.request.settimeout(node.config.operation_timeout + 1)
        request_id = None
        try:
            message = receive(self.request)
            request_id = message.get("request_id")
            if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128:
                raise ValueError("request_id must contain 1..128 characters")
            if not isinstance(message.get("op"), str):
                raise ValueError("op must be a string")
            result = node.dispatch(message)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            code = getattr(exc, "code", "REQUEST_ERROR")
            result = {"ok": False, "error": {"code": code, "message": str(exc)}}
            node.trace.emit(
                "request_error", request_id=request_id, code=code, detail=str(exc)
            )
        try:
            self.request.sendall(
                encode({"node": node.node, "request_id": request_id, **result})
            )
        except (OSError, ProtocolError) as exc:
            node.trace.emit("response_error", request_id=request_id, detail=str(exc))


class Node:
    def __init__(self, config: Config, node: str) -> None:
        self.config, self.node = config, node
        self.stopped = threading.Event()
        self.trace = Trace(config.output, node)

    def dispatch(self, message: dict) -> dict:
        op = message["op"]
        if op in ("PING", "STATUS"):
            return {"ok": True, "ready": True}
        if op == "STOP":
            self.stopped.set()
            return {"ok": True}
        raise ValueError(f"unsupported operation {op}")

    def start_background(self) -> None:
        """Replica mở thread gossip sau khi bind thành công."""

    def stop_background(self) -> None:
        """Replica chờ thread gossip kết thúc trước khi đóng server."""

    def run(self) -> None:
        with Server(self.config.addresses[self.node], Handler) as server:
            server.node = self
            server.timeout = 0.1
            self.trace.emit("ready", address=self.config.addresses[self.node])
            self.start_background()
            try:
                while not self.stopped.is_set():
                    server.handle_request()
            except KeyboardInterrupt:
                self.stopped.set()
            finally:
                self.stopped.set()
                self.stop_background()
                # Đánh thức socket đang chờ bằng timeout hữu hạn trong Handler.
                self.trace.emit("stopped")


def peer_list(value: object) -> list[str]:
    from .model import REPLICAS

    if not isinstance(value, list) or any(node not in REPLICAS for node in value):
        raise ValueError("expected a list of replica IDs")
    if len(value) != len(set(value)):
        raise ValueError("duplicate replica ID")
    return value


def delay_seconds(value: object) -> float:
    if type(value) not in (int, float) or not 0 <= value <= 10:
        raise ValueError("delay must be in [0, 10] seconds")
    return float(value)
