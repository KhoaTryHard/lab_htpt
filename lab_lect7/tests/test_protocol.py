"""Kiểm tra framing TCP thật và từ chối dữ liệu giao thức sai."""

import asyncio
import unittest

from session_proxy_lab.protocol import (
    MAX_FRAME,
    ProtocolError,
    encode,
    read_message,
    request,
)


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_fragmented_tcp_frame(self):
        async def server(reader, writer):
            message = await read_message(reader)
            raw = encode({"request_id": message["request_id"], "value": "Tiếng Việt"})
            for part in (raw[:7], raw[7:22], raw[22:]):
                writer.write(part)
                await writer.drain()
                await asyncio.sleep(0)
            writer.close()
            await writer.wait_closed()

        service = await asyncio.start_server(server, "127.0.0.1", 0)
        async with service:
            address = service.sockets[0].getsockname()[:2]
            reply = await request(address, {"request_id": "r"})
            self.assertEqual(reply["value"], "Tiếng Việt")

    async def test_bad_frames(self):
        for raw in (b"", b"{}", b"[]\n", b"no-json\n", b'{"x":NaN}\n', b'"\xff"\n'):
            with self.subTest(raw=raw), self.assertRaises(ProtocolError):
                reader = asyncio.StreamReader()
                reader.feed_data(raw)
                reader.feed_eof()
                await read_message(reader)

    async def test_large_frame_rejected(self):
        with self.assertRaises(ProtocolError):
            encode({"value": "x" * MAX_FRAME})

    async def test_nan_not_encoded(self):
        with self.assertRaises(ProtocolError):
            encode({"value": float("nan")})

    async def test_response_request_id_must_match(self):
        async def server(reader, writer):
            await read_message(reader)
            writer.write(encode({"request_id": "wrong"}))
            await writer.drain()
            writer.close()
            await writer.wait_closed()

        service = await asyncio.start_server(server, "127.0.0.1", 0)
        async with service:
            with self.assertRaises(ProtocolError):
                await request(service.sockets[0].getsockname()[:2], {"request_id": "r"})

    async def test_deadline_on_unresponsive_peer(self):
        done = asyncio.Event()

        async def server(reader, writer):
            try:
                await reader.read()
            finally:
                writer.close()
                await writer.wait_closed()
                done.set()

        service = await asyncio.start_server(server, "127.0.0.1", 0)
        async with service:
            with self.assertRaises(TimeoutError):
                await request(
                    service.sockets[0].getsockname()[:2], {"request_id": "r"}, 0.05
                )
            await asyncio.wait_for(done.wait(), 1)
