import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dfs_lab.protocol import LabError
from dfs_lab.storage import FileSystem


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.fs = FileSystem(Path(self.temp.name), chunk_size=8)

    def test_lookup_shared_handle_and_monotonic_mtime(self):
        first = self.fs.create("/docs/file.txt", b"v1")
        self.assertRegex(first["handle"], r"^0x[0-9A-F]{16}$")
        self.assertEqual(self.fs.lookup("/docs//file.txt")["handle"], first["handle"])
        updated = self.fs.write(first["handle"], b"v2")
        self.assertEqual(updated["handle"], first["handle"])
        self.assertGreater(updated["mtime"], first["mtime"])
        second = self.fs.create("/other", b"x")
        self.assertNotEqual(first["handle"], second["handle"])

    def test_chunk_boundaries_and_binary_round_trip(self):
        for i, data in enumerate(
            (
                b"",
                b"12345678",
                b"123456789",
                bytes(range(256)),
                "Tiếng Việt - dữ liệu phân tán".encode(),
            )
        ):
            with self.subTest(length=len(data)):
                attrs = self.fs.create(f"/file{i}", data)
                self.assertEqual(self.fs.read(attrs["handle"]), (data, attrs))
                item = self.fs.files[attrs["handle"]]
                self.assertEqual(len(item["chunks"]), (len(data) + 7) // 8)
                for chunk in item["chunks"]:
                    self.assertEqual(chunk["nodes"], ["DataNode_1", "DataNode_2"])
                    self.assertEqual(
                        self.fs.chunk_path("DataNode_1", chunk["id"]).read_bytes(),
                        self.fs.chunk_path("DataNode_2", chunk["id"]).read_bytes(),
                    )
                    self.assertFalse(
                        self.fs.chunk_path("DataNode_3", chunk["id"]).exists()
                    )

    def test_recovery_copies_all_chunks_to_third_directory(self):
        data = bytes(range(45))
        attrs = self.fs.create("/file", data)
        status = self.fs.status()
        result = self.fs.fail_node("DataNode_2")
        self.assertEqual(len(result["repairs"]), 6)
        self.assertFalse(result["under_replicated"])
        self.assertEqual(self.fs.read(attrs["handle"])[0], data)
        self.assertEqual(self.fs.attrs(attrs["handle"])["mtime"], attrs["mtime"])
        for chunk in status["files"][0]["chunks"]:
            original = self.fs.chunk_path("DataNode_1", chunk["id"]).read_bytes()
            self.assertEqual(
                self.fs.chunk_path("DataNode_3", chunk["id"]).read_bytes(), original
            )
        self.assertTrue(
            all(
                c["healthy_nodes"] == ["DataNode_1", "DataNode_3"]
                for c in self.fs.status()["files"][0]["chunks"]
            )
        )

    def test_failed_node_files_cannot_be_used_as_source(self):
        attrs = self.fs.create("/file", b"keep available")
        self.fs.fail_node("DataNode_2")
        degraded = self.fs.fail_node("DataNode_3")
        self.assertTrue(degraded["under_replicated"])
        self.assertFalse(degraded["repairs"])
        self.assertEqual(self.fs.read(attrs["handle"])[0], b"keep available")
        self.fs.fail_node("DataNode_1")
        with self.assertRaises(LabError) as ctx:
            self.fs.read(attrs["handle"])
        self.assertEqual(ctx.exception.code, "DATA_UNAVAILABLE")

    def test_corrupt_replica_is_skipped_and_not_reported_healthy(self):
        attrs = self.fs.create("/file", b"abcdefghijk")
        chunk = self.fs.files[attrs["handle"]]["chunks"][0]
        self.fs.chunk_path("DataNode_1", chunk["id"]).write_bytes(b"BADBYTES")
        self.assertEqual(self.fs.read(attrs["handle"])[0], b"abcdefghijk")
        self.assertEqual(
            self.fs.status()["files"][0]["chunks"][0]["healthy_nodes"], ["DataNode_2"]
        )
        result = self.fs.fail_node("DataNode_2")
        self.assertIn(chunk["id"], result["under_replicated"])
        self.assertNotIn(chunk["id"], [r["chunk_id"] for r in result["repairs"]])

    def test_failed_write_preserves_old_bytes_attributes_and_metadata(self):
        attrs = self.fs.create("/file", b"original")
        before = self.fs.status()
        original_store = self.fs._store
        calls = []

        def fail_second(path, data):
            calls.append(path)
            if len(calls) == 2:
                raise OSError("disk full")
            original_store(path, data)

        with patch.object(self.fs, "_store", side_effect=fail_second):
            with self.assertRaises(LabError) as ctx:
                self.fs.write(attrs["handle"], b"replacement with more chunks")
        self.assertEqual(ctx.exception.code, "STORAGE_ERROR")
        self.assertEqual(self.fs.status(), before)
        self.assertEqual(self.fs.read(attrs["handle"]), (b"original", attrs))
        self.assertFalse(any(path.exists() for path in calls))
        self.assertFalse(list(self.fs.root.rglob("*.tmp")))

    def test_insufficient_nodes_rejects_write_without_commit(self):
        attrs = self.fs.create("/file", b"old")
        self.fs.fail_node("DataNode_2")
        self.fs.fail_node("DataNode_3")
        with self.assertRaises(LabError) as ctx:
            self.fs.write(attrs["handle"], b"new")
        self.assertEqual(ctx.exception.code, "INSUFFICIENT_REPLICAS")
        self.assertEqual(self.fs.read(attrs["handle"]), (b"old", attrs))

    def test_invalid_paths_handles_and_unknown_file(self):
        for path in ("relative", "/docs/../secret", "/a\\b", None, ["/file"]):
            with self.subTest(path=path), self.assertRaises(LabError) as ctx:
                self.fs.lookup(path)
            self.assertEqual(ctx.exception.code, "BAD_PATH")
        with self.assertRaises(LabError) as ctx:
            self.fs.lookup("/missing")
        self.assertEqual(ctx.exception.code, "NOT_FOUND")
        with self.assertRaises(LabError) as ctx:
            self.fs.attrs("0xBAD")
        self.assertEqual(ctx.exception.code, "BAD_HANDLE")
