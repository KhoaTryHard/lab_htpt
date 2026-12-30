"""Cấu hình lỗi phải dừng sớm, trước khi mở server."""

import json
import tempfile
import unittest
from pathlib import Path

from session_proxy_lab.config import Config

ROOT = Path(__file__).resolve().parent.parent


class ConfigTests(unittest.TestCase):
    def load(self, change):
        data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        change(data)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return Config.load(path), Path(directory).resolve()

    def test_paths_are_relative_to_config(self):
        config, directory = self.load(lambda data: None)
        self.assertEqual(config.output, directory / "runs/manual/trace")

    def test_missing_replica_rejected(self):
        with self.assertRaises(ValueError):
            self.load(lambda data: data["addresses"].pop("S3"))

    def test_duplicate_addresses_rejected(self):
        def change(data):
            data["addresses"]["S3"] = data["addresses"]["S2"]

        with self.assertRaises(ValueError):
            self.load(change)

    def test_invalid_timing_and_batch_rejected(self):
        for key, value in (
            ("operation_timeout", 0),
            ("peer_timeout", -1),
            ("sync_interval", float("nan")),
            ("replication_delay", True),
            ("batch_size", 0),
            ("replication", "false"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.load(lambda data: data.update({key: value}))
