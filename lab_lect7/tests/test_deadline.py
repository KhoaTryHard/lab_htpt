"""Tách hết hạn toàn phiên và lỗi peer bằng đồng hồ điều khiển được."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from session_proxy_lab.model import Session
from session_proxy_lab.service import Proxy


class DeadlineTests(unittest.IsolatedAsyncioTestCase):
    async def probe(self, reply, expected, *, now=0.99, finish=1.01):
        session = Session(v_read=(0, 1, 0), v_write=(1, 0, 0))
        original = session.to_dict()
        proxy = Proxy.__new__(Proxy)
        proxy.config = SimpleNamespace(operation_timeout=1, peer_timeout=0.3)
        proxy.trace = Mock()
        proxy.rpc = AsyncMock(side_effect=[reply])
        request = dict(server="S2", key="k", request_id="r1")
        with patch("session_proxy_lab.service.asyncio") as aio:
            aio.get_running_loop.return_value.time.side_effect = [0, now, finish]
            result = await proxy.read(request, session)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], expected)
        self.assertAlmostEqual(
            proxy.rpc.await_args.kwargs["timeout"], min(1 - now, 0.3)
        )
        self.assertEqual(session.to_dict(), original)

    async def test_last_check_uses_session_budget(self):
        await self.probe(TimeoutError(), "SESSION_NOT_READY")

    async def test_peer_timeout_before_deadline(self):
        await self.probe(TimeoutError(), "REPLICA_UNAVAILABLE", now=0.2)

    async def test_refused_connection_near_deadline(self):
        await self.probe(ConnectionRefusedError(), "REPLICA_UNAVAILABLE")

    async def test_late_success_cannot_advance_session(self):
        await self.probe({"ready": True, "vector": [2, 2, 2]}, "SESSION_NOT_READY")
