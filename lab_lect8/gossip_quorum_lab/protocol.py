"""JSON UTF-8 với prefix độ dài 4 byte; mỗi kết nối mang một RPC."""

import json
import math
import socket
import struct
import time
import uuid

MAX_FRAME = 1024 * 1024


class ProtocolError(ValueError):
    """Frame hoặc nội dung không hợp lệ."""


def encode(message: dict) -> bytes:
    try:
        body = json.dumps(message, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise ProtocolError("invalid JSON message") from exc
    if not 0 < len(body) <= MAX_FRAME:
        raise ProtocolError("frame exceeds 1 MiB")
    return struct.pack("!I", len(body)) + body


def exact(sock: socket.socket, size: int, deadline: float | None = None) -> bytes:
    pieces = bytearray()
    while len(pieces) < size:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("frame deadline exceeded")
            sock.settimeout(remaining)
        piece = sock.recv(size - len(pieces))
        if not piece:
            raise ProtocolError("truncated frame")
        pieces.extend(piece)
    return bytes(pieces)


def unique(pairs: list[tuple]) -> dict:
    data = {}
    for key, value in pairs:
        if key in data:
            raise ProtocolError("duplicate JSON field")
        data[key] = value
    return data


def reject_constant(value: str) -> None:
    raise ProtocolError(f"non-finite JSON number: {value}")


def finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ProtocolError("JSON number exceeds finite range")
    return number


def receive(sock: socket.socket) -> dict:
    timeout = sock.gettimeout()
    deadline = time.monotonic() + timeout if timeout is not None else None
    size = struct.unpack("!I", exact(sock, 4, deadline))[0]
    if not 0 < size <= MAX_FRAME:
        raise ProtocolError("invalid frame length")
    try:
        data = json.loads(
            exact(sock, size, deadline).decode("utf-8"),
            object_pairs_hook=unique,
            parse_constant=reject_constant,
            parse_float=finite_float,
        )
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ProtocolError("invalid JSON frame") from exc
    if not isinstance(data, dict):
        raise ProtocolError("message must be an object")
    return data


def request(address: tuple[str, int], message: dict, timeout: float = 3.0) -> dict:
    message = {"request_id": uuid.uuid4().hex, **message}
    with socket.create_connection(address, timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(encode(message))
        result = receive(sock)
    if result.get("request_id") != message["request_id"]:
        raise ProtocolError("response request ID mismatch")
    return result
