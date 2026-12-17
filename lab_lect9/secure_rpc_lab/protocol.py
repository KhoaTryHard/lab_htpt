"""Frame TCP: 4 byte big-endian + JSON UTF-8; moi lan doc co timeout."""

import socket
import struct
import time

from .crypto import canonical, parse_json

MAX_FRAME = 1024 * 1024


def recv_exact(sock: socket.socket, length: int, deadline=None) -> bytes:
    chunks = bytearray()
    while len(chunks) < length:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("frame deadline exceeded")
            sock.settimeout(remaining)
        chunk = sock.recv(length - len(chunks))
        if not chunk:
            raise EOFError("peer closed the connection")
        chunks.extend(chunk)
    return bytes(chunks)


def encode_frame(message: dict) -> bytes:
    data = canonical(message)
    if not 0 < len(data) <= MAX_FRAME:
        raise ValueError("frame exceeds limit")
    return struct.pack("!I", len(data)) + data


def send_frame(sock: socket.socket, message: dict) -> None:
    sock.sendall(encode_frame(message))


def recv_frame(sock: socket.socket) -> dict:
    timeout = sock.gettimeout()
    deadline = None if timeout is None else time.monotonic() + timeout
    try:
        size = struct.unpack("!I", recv_exact(sock, 4, deadline))[0]
        if not 0 < size <= MAX_FRAME:
            raise ValueError("invalid frame length")
        value = parse_json(recv_exact(sock, size, deadline))
        if not isinstance(value, dict):
            raise ValueError("frame must contain an object")
        return value
    finally:
        sock.settimeout(timeout)


def request(address: tuple[str, int], message: dict, timeout: float = 2.0) -> dict:
    with socket.create_connection(address, timeout=timeout) as sock:
        send_frame(sock, message)
        return recv_frame(sock)
