import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dfs_lab.client import Client
from dfs_lab.protocol import LabError, encode_data
from dfs_lab.server import DFSServer
from dfs_lab.storage import FileSystem
from dfs_lab.trace import Trace


class ClientCacheTests(unittest.TestCase):
    """Đồng hồ giả chỉ dùng cho unit test TTL; dữ liệu vẫn qua socket thật."""

    def setUp(self):
        import threading

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.fs = FileSystem(root / "storage", 8)
        self.attrs = self.fs.create("/file", b"initial")
        self.server = DFSServer(
            ("127.0.0.1", 0), self.fs, Trace(root / "trace", "SERVER")
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.01}
        )
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.now = 100.0
        self.client = Client(
            self.server.server_address, "CLIENT_1", ttl=3, clock=lambda: self.now
        )
        self.handle = self.client.execute({"op": "OPEN", "path": "/file"})["handle"]

    def stop_server(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()

    def command(self, op, **fields):
        return self.client.execute({"op": op, **fields})

    def test_stale_read_within_ttl_then_invalidate_after_expiry(self):
        self.fs.write(self.handle, b"changed")
        self.now += 2.9
        cached = self.command("READ")
        self.assertEqual(cached["data_b64"], encode_data(b"initial"))
        self.assertFalse(cached["revalidated"])
        self.now += 0.1
        fresh = self.command("READ")
        self.assertTrue(fresh["invalidated"])
        self.assertEqual(fresh["data_b64"], encode_data(b"changed"))
        self.assertEqual(self.client.rpc_counts, {"LOOKUP": 1, "GETATTR": 2, "READ": 2})

    def test_expired_but_unchanged_mtime_does_not_refetch_bytes(self):
        self.now += 3
        result = self.command("READ")
        self.assertTrue(result["revalidated"])
        self.assertFalse(result["invalidated"])
        self.assertEqual(self.client.rpc_counts["READ"], 1)
        self.assertEqual(self.client.rpc_counts["GETATTR"], 2)

    def test_open_revalidates_before_ttl_expiry(self):
        self.command("CLOSE")
        attrs = self.fs.write(self.handle, b"new after close")
        self.now += 0.1
        opened = self.command("OPEN", path="/file")
        self.assertTrue(opened["refetched"])
        self.assertEqual(opened["mtime"], attrs["mtime"])
        self.assertEqual(
            self.command("READ")["data_b64"], encode_data(b"new after close")
        )

    def test_write_is_local_until_close_and_own_dirty_reads_survive_expiry(self):
        self.command("WRITE", data_b64=encode_data(b"local dirty"))
        self.assertEqual(self.fs.read(self.handle)[0], b"initial")
        self.assertEqual(self.fs.attrs(self.handle)["mtime"], self.attrs["mtime"])
        self.now += 5
        dirty = self.command("READ")
        self.assertTrue(dirty["dirty"])
        self.assertFalse(dirty["revalidated"])
        self.assertEqual(dirty["data_b64"], encode_data(b"local dirty"))
        closed = self.command("CLOSE")
        self.assertTrue(closed["flushed"])
        self.assertEqual(self.fs.read(self.handle)[0], b"local dirty")
        self.assertGreater(closed["mtime"], self.attrs["mtime"])

    def test_failed_close_keeps_dirty_open_cache(self):
        self.command("WRITE", data_b64=encode_data(b"pending"))
        self.fs.fail_node("DataNode_2")
        self.fs.fail_node("DataNode_3")
        with self.assertRaises(LabError) as ctx:
            self.command("CLOSE")
        self.assertEqual(ctx.exception.code, "INSUFFICIENT_REPLICAS")
        self.assertTrue(self.client.cache[self.handle].dirty)
        self.assertTrue(self.client.cache[self.handle].opened)
        self.assertEqual(self.fs.read(self.handle)[0], b"initial")

    def test_clean_close_sends_no_write_and_closed_file_cannot_be_read(self):
        result = self.command("CLOSE")
        self.assertFalse(result["flushed"])
        self.assertNotIn("WRITE", self.client.rpc_counts)
        with self.assertRaises(LabError) as ctx:
            self.command("READ")
        self.assertEqual(ctx.exception.code, "NOT_OPEN")

    def test_disconnected_server_cannot_silently_validate_old_cache(self):
        self.now += 4
        with patch(
            "dfs_lab.client.rpc", side_effect=LabError("UNAVAILABLE", "offline")
        ):
            with self.assertRaises(LabError) as ctx:
                self.command("READ")
        self.assertEqual(ctx.exception.code, "UNAVAILABLE")
        self.assertEqual(self.client.cache[self.handle].data, b"initial")
        self.assertEqual(self.client.cache[self.handle].validated_at, 100)
