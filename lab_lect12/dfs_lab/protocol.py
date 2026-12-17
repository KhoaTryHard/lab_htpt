"""Một RPC trên mỗi kết nối TCP; frame JSON có tiền tố độ dài 4 byte."""

import base64
import binascii
import json
import socket
import struct
import uuid

MAX_FRAME = 4 * 1024 * 1024
MAX_FILE = 1024 * 1024


class LabError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def encode_data(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def decode_data(value: str) -> bytes:
    try:
        if not isinstance(value, str):
            raise ValueError("data_b64 must be a string")
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise LabError("BAD_REQUEST", "Invalid Base64 data") from exc
    if len(data) > MAX_FILE:
        raise LabError("FILE_TOO_LARGE", "Maximum file size is 1 MiB")
    return data


def receive_exact(sock: socket.socket, size: int) -> bytes:
    parts = bytearray()
    while len(parts) < size:
        block = sock.recv(size - len(parts))
        if not block:
            raise LabError("BAD_FRAME", "Connection closed before the complete frame")
        parts.extend(block)
    return bytes(parts)


def send_frame(sock: socket.socket, value: dict) -> None:
    payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
    if len(payload) > MAX_FRAME:
        raise LabError("BAD_FRAME", "Frame exceeds 4 MiB")
    sock.sendall(struct.pack("!I", len(payload)) + payload)


def receive_frame(sock: socket.socket) -> dict:
    size = struct.unpack("!I", receive_exact(sock, 4))[0]
    if not 0 < size <= MAX_FRAME:
        raise LabError("BAD_FRAME", "Frame length must be between 1 byte and 4 MiB")
    try:
        result = json.loads(receive_exact(sock, size).decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise LabError("BAD_FRAME", "Frame must contain valid UTF-8 JSON") from exc
    if not isinstance(result, dict):
        raise LabError("BAD_FRAME", "JSON frame must be an object")
    return result


def rpc(address: tuple[str, int], op: str, *, trace=None, timeout=5.0, **fields):
    request_id = uuid.uuid4().hex
    request = {"request_id": request_id, "op": op, **fields}
    if trace:
        trace.record("rpc_send", request_id=request_id, op=op)
    try:
        with socket.create_connection(address, timeout=timeout) as sock:
            sock.settimeout(timeout)
            send_frame(sock, request)
            response = receive_frame(sock)
    except TimeoutError as exc:
        if trace:
            trace.record("rpc_error", request_id=request_id, op=op, code="RPC_TIMEOUT")
        raise LabError(
            "RPC_TIMEOUT", f"{op} timed out; write outcome may be uncertain"
        ) from exc
    except OSError as exc:
        if trace:
            trace.record("rpc_error", request_id=request_id, op=op, code="UNAVAILABLE")
        raise LabError("UNAVAILABLE", f"Cannot complete {op}: {exc}") from exc
    if response.get("request_id") != request_id or not isinstance(
        response.get("ok"), bool
    ):
        raise LabError("BAD_RESPONSE", "RPC response identity or status is invalid")
    if trace:
        trace.record("rpc_receive", request_id=request_id, op=op, ok=response["ok"])
    if not response["ok"]:
        error = response.get("error", {})
        raise LabError(
            error.get("code", "REMOTE_ERROR"), error.get("message", "RPC failed")
        )
    return response["result"]
