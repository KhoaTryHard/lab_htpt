import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from dht_lab.demo import DemoManager, choose_base_port
from tests.support import free_ports


class DemoLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_process_creation_error_closes_log(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = DemoManager(directory, free_ports(1), count=1)
            with (
                patch(
                    "dht_lab.demo.subprocess.Popen", side_effect=OSError("cannot spawn")
                ),
                self.assertRaises(OSError),
            ):
                await manager.start_all()
            self.assertFalse(manager.logs)
            self.assertFalse(manager.children)

    async def test_occupied_port_does_not_stop_other_listener(self):
        with tempfile.TemporaryDirectory() as directory, socket.socket() as occupied:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen()
            manager = DemoManager(directory, occupied.getsockname()[1], count=1)
            with self.assertRaises(OSError):
                await manager.start_all()
            self.assertFalse(manager.children)
            self.assertGreater(occupied.fileno(), 0)
            await manager.close()

    async def test_child_start_failure_rolls_back_owned_process(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = DemoManager(directory, free_ports(2), count=2)
            real_popen = subprocess.Popen
            calls = 0

            def fail_second_child(command, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 2:
                    command = [sys.executable, "-c", "raise SystemExit(7)"]
                return real_popen(command, **kwargs)

            with (
                patch("dht_lab.demo.subprocess.Popen", side_effect=fail_second_child),
                self.assertRaises(RuntimeError),
            ):
                await manager.start_all()
            self.assertEqual(len(manager.process_history), 2)
            self.assertTrue(
                all(child.poll() is not None for child in manager.process_history)
            )
            await manager.close()


class PortSelectionTests(unittest.TestCase):
    def test_occupied_relocation_ip_uses_other_ports(self):
        with socket.socket() as occupied:
            occupied.bind(("127.0.0.2", 0))
            occupied.listen()
            preferred = occupied.getsockname()[1]
            selected = choose_base_port(1, preferred)
            self.assertNotEqual(selected, preferred)
            self.assertGreater(occupied.fileno(), 0)
