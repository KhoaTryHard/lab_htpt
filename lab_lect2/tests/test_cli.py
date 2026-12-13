"""Kiem thu cac lenh CLI voi node giao tiep qua TCP."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dht_lab.demo import DemoManager
from dht_lab.readiness import wait_for_nodes
from tests.support import free_ports

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.IsolatedAsyncioTestCase):
    async def test_register_lookup_send_status_and_inspect(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = DemoManager(directory, free_ports(2), count=2)

            async def command(*args):
                result = await asyncio.to_thread(
                    subprocess.run,
                    [sys.executable, "-B", "-m", "dht_lab.cli", *args],
                    cwd=ROOT,
                    env={
                        **os.environ,
                        "PYTHONPATH": str(ROOT / "src"),
                        "PYTHONUTF8": "1",
                    },
                    capture_output=True,
                    encoding="utf-8",
                    timeout=45,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)

            try:
                await manager.start_all()
                await wait_for_nodes(list(manager.refs.values()), 60)
                seed = f"127.0.0.1:{manager.refs['node-a'].port}"
                target = manager.refs["node-b"]
                registration = await command(
                    "client",
                    "register",
                    "cli-service",
                    "--host",
                    target.host,
                    "--port",
                    str(target.port),
                    "--node-id",
                    str(target.node_id),
                    "--seed",
                    seed,
                )
                self.assertGreaterEqual(registration["acknowledgements"], 2)
                lookup = await command(
                    "client", "lookup", "cli-service", "--seed", seed
                )
                self.assertEqual(lookup["record"]["node_id"], target.node_id)
                status = await command("client", "status", "--seed", seed)
                self.assertEqual(status["name"], "node-a")
                sent = await command(
                    "client",
                    "send",
                    "node-b",
                    "--from",
                    "test-cli",
                    "--message",
                    "Xin chào",
                    "--message-id",
                    "cli-001",
                    "--seed",
                    seed,
                )
                self.assertTrue(sent["delivered"])
                inbox = await command(
                    "node",
                    "inspect",
                    "--messages",
                    "--seed",
                    f"{target.host}:{target.port}",
                )
                self.assertEqual(inbox["messages"][0]["body"], "Xin chào")
                inspected = await command("node", "inspect", "--seed", seed)
                self.assertEqual(len(inspected["fingers"]), 32)
            finally:
                await manager.close()
