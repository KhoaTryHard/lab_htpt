"""RPC JSON Lines qua TCP: gom đủ frame, giới hạn kích thước và deadline."""

import asyncio
import json

MAX_FRAME = 1024 * 1024


class ProtocolError(ValueError):
    """Dữ liệu không đúng giao thức."""


def encode(message: dict) -> bytes:
    try:
        data = (
            json.dumps(
                message, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )
            + "\n"
        ).encode("utf-8")
    except (ValueError, TypeError) as exc:
        raise ProtocolError("Message is not valid JSON") from exc
    if len(data) > MAX_FRAME:
        raise ProtocolError("Message exceeds 1 MiB")
    return data


def reject_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant: {value}")


async def read_message(reader: asyncio.StreamReader) -> dict:
    try:
        raw = await reader.readline()
    except (ValueError, asyncio.LimitOverrunError) as exc:
        raise ProtocolError("Oversized frame") from exc
    if not raw or not raw.endswith(b"\n") or len(raw) > MAX_FRAME:
        raise ProtocolError("Missing, incomplete or oversized frame")
    try:
        data = json.loads(raw.decode("utf-8"), parse_constant=reject_constant)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ProtocolError("Invalid UTF-8 JSON") from exc
    if not isinstance(data, dict):
        raise ProtocolError("Message must be a JSON object")
    return data


async def request(
    address: tuple[str, int], message: dict, timeout: float = 3.0
) -> dict:
    async def exchange() -> dict:
        reader, writer = await asyncio.open_connection(*address, limit=MAX_FRAME)
        try:
            writer.write(encode(message))
            await writer.drain()
            response = await read_message(reader)
            if response.get("request_id") != message.get("request_id"):
                raise ProtocolError("Response request ID does not match")
            return response
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass  # Peer đã ngắt kết nối; socket cục bộ vẫn được đóng.

    return await asyncio.wait_for(exchange(), timeout)
