import contextlib
import io
import json
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from secure_rpc_lab.cli import main
from secure_rpc_lab.config import Config
from secure_rpc_lab.demo import run_demo
from secure_rpc_lab.harness import ROOT
from secure_rpc_lab.protocol import request
from secure_rpc_lab.scenarios import DEFAULT_SCENARIOS, slide40


class PresentationTests(unittest.TestCase):
    def test_default_demo_live_output_one_cluster_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo"
            lines = []

            def observe(line, **kwargs):
                self.assertTrue(kwargs.get("flush"))
                lines.append(line)
                if line.startswith("[CHECK] Read"):
                    config = Config.load(output / "cluster/alice.json")
                    self.assertTrue(
                        request(config.addresses["Bob"], {"type": "PING"})["ready"]
                    )

            with patch("builtins.print", side_effect=observe):
                summary = run_demo(output=output)
            self.assertTrue(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])
            self.assertEqual(summary["cluster_count"], 1)
            self.assertEqual(len(set(summary["startup"]["process_ids"].values())), 3)
            self.assertEqual(
                [s["scenario"] for s in summary["scenarios"]], list(DEFAULT_SCENARIOS)
            )
            self.assertLessEqual(len(lines), 35)
            self.assertIn("[CLIENT] Secure Channel Established with Server_Bob!", lines)
            scenarios = [s["evidence"] for s in summary["scenarios"]]
            self.assertEqual(scenarios[1]["before"], scenarios[1]["after"])
            self.assertEqual(scenarios[2]["accepted"], scenarios[2]["after"])
            for role in ("Alice", "Bob", "KDC"):
                self.assertTrue(
                    (output / "cluster/trace" / role / "trace.jsonl").is_file()
                )

    def test_quiet_cli_emits_one_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [
                    sys.executable,
                    "-E",
                    "-B",
                    "-m",
                    "secure_rpc_lab",
                    "demo",
                    "--quiet",
                    "--output-dir",
                    str(Path(tmp) / "quiet"),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)["passed"])
            self.assertEqual(len(result.stdout.splitlines()), 1)
            self.assertEqual(result.stderr, "")

    def test_failure_stops_remaining_scenarios_and_cleans_up(self):
        def fail(cluster, emit):
            self.assertTrue(cluster.read("Balance")["ok"])
            raise RuntimeError("injected failure")

        def must_not_run(cluster, emit):
            self.fail("demo continued after failure")

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "failure"
            with (
                patch(
                    "secure_rpc_lab.demo.SCENARIOS",
                    {"slide40": slide40, "integrity": fail, "replay": must_not_run},
                ),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(main(["demo", "--output-dir", str(output)]), 1)
            summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
            self.assertFalse(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])
            self.assertEqual(len(summary["scenarios"]), 2)

    def test_keyboard_interrupt_closes_processes_and_ports(self):
        addresses = []

        def interrupt(cluster, emit):
            addresses.extend(cluster.config.addresses.values())
            raise KeyboardInterrupt

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "interrupt"
            with (
                patch("secure_rpc_lab.demo.SCENARIOS", {"slide40": interrupt}),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(
                    main(
                        [
                            "demo",
                            "--scenario",
                            "slide40",
                            "--quiet",
                            "--output-dir",
                            str(output),
                        ]
                    ),
                    130,
                )
            summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
            self.assertFalse(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])
            for address in addresses:
                with socket.socket() as sock:
                    sock.settimeout(0.2)
                    self.assertNotEqual(sock.connect_ex(address), 0)

    def test_busy_port_startup_failure_cleans_other_child(self):
        from secure_rpc_lab.harness import Cluster

        with tempfile.TemporaryDirectory() as tmp:
            cluster = Cluster(Path(tmp) / "busy")
            with socket.socket() as occupied:
                occupied.bind(cluster.config.addresses["Bob"])
                occupied.listen()
                # Bob ne bind duoc; cleanup van phai ket thuc hai child process.
                try:
                    cluster.__enter__()
                    self.fail("startup succeeded on busy port")
                except (RuntimeError, AssertionError):
                    self.assertTrue(
                        all(p.poll() is not None for p in cluster.processes.values())
                    )
            cluster.close()
            self.assertTrue(cluster.cleanup_verified)
