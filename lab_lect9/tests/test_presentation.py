import contextlib
import io
import json
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from secure_rpc_lab.cli import main
from secure_rpc_lab.client import Client, UncertainWrite
from secure_rpc_lab.config import Config
from secure_rpc_lab.demo import run_demo
from secure_rpc_lab.harness import ROOT, Cluster
from secure_rpc_lab.presentation import short_nonce
from secure_rpc_lab.protocol import request
from secure_rpc_lab.scenarios import DEFAULT_SCENARIOS, slide40


class PresentationTests(unittest.TestCase):
    def test_default_demo_live_output_one_cluster_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo"
            lines = []
            live_reads = []

            def observe(line, **kwargs):
                self.assertTrue(kwargs.get("flush"))
                lines.append(line)
                if line.startswith("[CHECK]"):
                    config = Config.load(output / "cluster/alice.json")
                    self.assertTrue(
                        request(config.addresses["Bob"], {"type": "PING"})["ready"]
                    )
                    with Client(config) as observer:
                        live_reads.append(observer.rpc("Read", "Balance"))

            with patch("builtins.print", side_effect=observe):
                summary = run_demo(output=output)
            self.assertTrue(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])
            self.assertEqual(summary["cluster_count"], 1)
            self.assertEqual(len(set(summary["startup"]["process_ids"].values())), 3)
            self.assertEqual(
                [s["scenario"] for s in summary["scenarios"]], list(DEFAULT_SCENARIOS)
            )
            text = "\n".join(lines)
            self.assertLessEqual(
                len([line for line in text.splitlines() if line.strip()]), 30
            )
            self.assertIn("AES-CBC + HMAC-SHA256", text)
            self.assertIn("Đã thiết lập Secure Channel", text)
            self.assertLess(
                text.index("Đã gửi đáp án R_B - 1"), text.index("Đáp án R_B - 1 hợp lệ")
            )
            self.assertLess(
                text.index("Đáp án R_B - 1 hợp lệ"), text.index("Đã gửi Write")
            )
            self.assertEqual(
                sum(line.startswith("[SERVER] HMAC-SHA256 hợp lệ") for line in lines), 1
            )
            self.assertIn("revision trước=1, sau=1", text)
            self.assertIn("revision trước phát lại=2, sau=2", text)
            replay_nonces = re.findall(r"nonce=([0-9a-f]+…[0-9a-f]+)", text)
            self.assertEqual(len(replay_nonces), 2)
            self.assertEqual(replay_nonces[0], replay_nonces[1])
            for pid in summary["startup"]["process_ids"].values():
                self.assertIn(str(pid), lines[0])
            scenarios = [s["evidence"] for s in summary["scenarios"]]
            self.assertEqual(scenarios[1]["before"], scenarios[1]["after"])
            self.assertEqual(scenarios[2]["accepted"], scenarios[2]["after"])
            self.assertEqual(
                live_reads,
                [scenarios[0]["read"], scenarios[1]["after"], scenarios[2]["after"]],
            )
            alice_events = [
                json.loads(line)
                for line in (output / "cluster/trace/Alice/trace.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]
            ra = next(e["ra"] for e in alice_events if e["event"] == "grant_verified")
            self.assertEqual(len(ra), 32)
            self.assertIn(short_nonce(ra), text)
            self.assertNotIn(ra, text)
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
                encoding="utf-8",
                timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)["passed"])
            self.assertEqual(len(result.stdout.splitlines()), 1)
            self.assertEqual(result.stderr, "")

    def test_utf8_cli_in_legacy_mode_and_unicode_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            command = [
                sys.executable,
                "-X",
                "utf8=0",
                "-E",
                "-B",
                "-m",
                "secure_rpc_lab",
                "demo",
                "--scenario",
                "slide40",
                "--output-dir",
                str(Path(tmp) / "trình-bày"),
            ]
            result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
            text = result.stdout.decode("utf-8")
            self.assertIn("Đã thiết lập Secure Channel", text)
            self.assertIn("trình-bày", text)
            self.assertNotIn("\ufffd", text)
            self.assertEqual(result.stderr, b"")
            # Thư mục không còn rỗng: lỗi cũng phải là UTF-8, không báo gửi/thành công.
            failed = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=30)
            self.assertEqual(failed.returncode, 1)
            self.assertIn("CHƯA ĐẠT", failed.stderr.decode("utf-8"))
            self.assertEqual(failed.stdout, b"")

    def test_failed_send_does_not_claim_transmission_or_success(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            Cluster(Path(tmp) / "send-error") as cluster,
        ):
            lines = []
            client = cluster.client(lines.append)
            with patch(
                "secure_rpc_lab.client.send_frame",
                side_effect=OSError("injected send failure"),
            ):
                with self.assertRaises(OSError):
                    client.connect()
            self.assertFalse(
                any(
                    "chuyển Ticket_Bob" in line or "Đã thiết lập" in line
                    for line in lines
                )
            )
            with cluster.client(lines.append) as client:
                lines.clear()
                with patch(
                    "secure_rpc_lab.client.send_frame",
                    side_effect=OSError("injected send failure"),
                ):
                    with self.assertRaises(UncertainWrite):
                        client.rpc("Write", "not-sent", 500)
                self.assertEqual(lines, [])
            self.assertFalse(cluster.read("not-sent")["found"])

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
