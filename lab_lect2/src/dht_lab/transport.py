"""Tai su dung ket noi TCP; moi peer chi co mot RPC dang cho phan hoi."""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any

from .protocol import read_message, write_message


class RpcPool:
    def __init__(self) -> None:
        self.channels: dict[
            tuple[str, int], tuple[asyncio.StreamReader, asyncio.StreamWriter]
        ] = {}
        self.locks: dict[tuple[str, int], asyncio.Lock] = {}
        self.closed = False

    async def request(
        self, host: str, port: int, message: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        if self.closed:
            raise ConnectionError("RPC pool is closed")
        endpoint = (host, port)
        lock = self.locks.setdefault(endpoint, asyncio.Lock())
        async with asyncio.timeout(timeout):
            async with lock:
                if self.closed:
                    raise ConnectionError("RPC pool is closed")
                channel = self.channels.get(endpoint)
                if channel and (channel[0].at_eof() or channel[1].is_closing()):
                    channel[1].close()
                    self.channels.pop(endpoint, None)
                    channel = None
                if channel is None:
                    channel = await asyncio.open_connection(host, port)
                    self.channels[endpoint] = channel
                reader, writer = channel
                try:
                    await write_message(writer, message)
                    return await read_message(reader)
                except BaseException as exc:
                    self.channels.pop(endpoint, None)
                    writer.close()
                    if isinstance(exc, asyncio.IncompleteReadError):
                        raise ConnectionError("peer closed the RPC channel") from exc
                    raise

    async def close(self) -> None:
        self.closed = True
        channels = list(self.channels.values())
        self.channels.clear()
        for _, writer in channels:
            writer.close()
        for _, writer in channels:
            with contextlib.suppress(Exception):
                await writer.wait_closed()
