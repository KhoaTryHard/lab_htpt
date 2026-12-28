"""Kiem thu luot chay lab, bao loi va don tien trinh khi nhan SIGINT."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import free_ports

ROOT = Path(__file__).resolve().parents[1]


class RunnerTests(unittest.TestCase):
    def run_command(self, directory, extra=(), code=None):
        env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
        command = [sys.executable, "-B", str(ROOT / "run.py")]
        if code is not None:
            command = [sys.executable, "-B", "-c", code]
        result = subprocess.run(
            [
                *command,
                "--output-dir",
                directory,
                "--benchmark-nodes",
                "4",
                "--queries",
                "10",
                "--runs",
                "1",
                *extra,
            ],
            cwd=directory,
            env=env,
            capture_output=True,
            encoding="utf-8",
            timeout=150,
        )
        reports = sorted(
            Path(directory).glob("*/demo.json"), key=lambda p: p.stat().st_mtime_ns
        )
        self.assertTrue(reports, result.stdout + result.stderr)
        report = json.loads(reports[-1].read_text(encoding="utf-8"))
        self.assertEqual(
            result.returncode, report["exit_code"], result.stdout + result.stderr
        )
        cleanup = next(step for step in report["steps"] if step["id"] == "cleanup")
        self.assertEqual(cleanup["status"], "PASS", result.stdout)
        self.assertTrue(cleanup["evidence"]["all_stopped"])
        self.assertTrue(
            all(p["returncode"] is not None for p in cleanup["evidence"]["processes"])
        )
        manifest = reports[-1].parent / "data" / "endpoints.json"
        if manifest.exists():
            refs = json.loads(manifest.read_text(encoding="utf-8"))
            for ref in refs.values():
                for host in ("127.0.0.1", "127.0.0.2"):
                    with socket.socket() as probe:
                        probe.settimeout(0.1)
                        # Cong bi chiem do kiem thu tao ra, khong thuoc tien trinh demo.
                        if report["steps"][0]["status"] == "PASS":
                            self.assertNotEqual(
                                probe.connect_ex((host, ref["port"])), 0
                            )
        return result, report, reports[-1]

    def test_rpc_demo_only(self):
        with tempfile.TemporaryDirectory() as directory:
            result, report, _ = self.run_command(directory, ["--rpc-demo"])
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual([s["id"] for s in report["steps"]],
                             ["prepare", "ring", "registry", "cleanup"])
            lookup = report["steps"][2]["evidence"]["lookup"]
            self.assertEqual(lookup["record"]["name"], "node-c")
            self.assertEqual(result.stdout.count(lookup["request_id"]), 2)
            self.assertIn("RESOLVE", result.stdout)

    def test_full_cli_workflow_and_repeated_run_with_occupied_default(self):
        with tempfile.TemporaryDirectory() as directory, socket.socket() as occupied:
            try:
                occupied.bind(("127.0.0.1", 7101))
                occupied.listen()
            except OSError:
                pass  # Cong da co listener; van kiem tra duoc co che tu chon cong khac.
            result, report, first_path = self.run_command(directory)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(all(s["status"] == "PASS" for s in report["steps"]))
            self.assertNotEqual(report["steps"][0]["evidence"]["base_port"], 7101)
            ring = report["steps"][1]["evidence"]["statuses"]
            self.assertEqual(len(ring), 5)
            self.assertTrue(all(len(s["fingers"]) == 32 for s in ring))
            registry = report["steps"][2]["evidence"]
            self.assertGreaterEqual(registry["registration"]["acknowledgements"], 2)
            self.assertLessEqual(registry["lookup"]["record_reads"], 3)
            messaging = report["steps"][3]["evidence"]
            self.assertTrue(messaging["duplicate"]["ack"]["duplicate"])
            self.assertEqual(len(messaging["inbox"]), 1)
            failure = report["steps"][4]["evidence"]
            self.assertNotEqual(failure["stopped_owner"], "node-c")
            self.assertEqual(
                failure["stopped_owner"], registry["lookup"]["owner"]["name"]
            )
            self.assertTrue(failure["delivery"]["delivered"])
            relocation = report["steps"][5]["evidence"]
            self.assertNotEqual(
                relocation["before"]["host"], relocation["after"]["host"]
            )
            self.assertEqual(
                relocation["before"]["node_id"], relocation["after"]["node_id"]
            )
            self.assertGreater(
                relocation["after"]["revision"], relocation["before"]["revision"]
            )
            self.assertEqual(len(relocation["inbox"]), 3)
            benchmark = json.loads((first_path.parent / "benchmark.json").read_text())
            self.assertEqual(len(benchmark), 1)
            self.assertEqual(benchmark[0]["mode"], "natural")
            self.assertEqual(benchmark[0]["errors"], 0)
            original = first_path.read_bytes()
            second, report2, second_path = self.run_command(directory)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertNotEqual(first_path, second_path)
            self.assertEqual(first_path.read_bytes(), original)
            self.assertNotEqual(report["run_id"], report2["run_id"])

    def test_explicit_occupied_port_reports_failure_without_stopping_listener(self):
        with tempfile.TemporaryDirectory() as directory, socket.socket() as occupied:
            port = free_ports(5)
            occupied.bind(("127.0.0.1", port))
            occupied.listen()
            result, report, _ = self.run_command(directory, ["--base-port", str(port)])
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertEqual(report["steps"][0]["status"], "FAIL")
            self.assertEqual(report["steps"][1]["status"], "SKIPPED")
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                pass

    def test_sigint_during_startup_cleans_owned_processes(self):
        code = f"""
import json, signal, sys, threading, time
from pathlib import Path
sys.path.insert(0, {str(ROOT / "src")!r})
from dht_lab.runner import main
def interrupt():
    directory = Path(sys.argv[sys.argv.index('--output-dir') + 1])
    end = time.monotonic() + 30
    while time.monotonic() < end:
        for manifest in directory.glob('*/data/endpoints.json'):
            try:
                refs = json.loads(manifest.read_text(encoding='utf-8'))
                if refs['node-a']['revision'] >= 1:
                    signal.raise_signal(signal.SIGINT)
                    return
            except (OSError, ValueError):
                pass
        time.sleep(0.05)
    signal.raise_signal(signal.SIGINT)
threading.Thread(target=interrupt, daemon=True).start()
raise SystemExit(main())
"""
        with tempfile.TemporaryDirectory() as directory:
            result, report, _ = self.run_command(directory, code=code)
            self.assertEqual(result.returncode, 130, result.stdout + result.stderr)
            self.assertEqual(report["status"], "CANCELLED")
            cleanup = report["steps"][-1]["evidence"]
            self.assertGreaterEqual(len(cleanup["processes"]), 1)
