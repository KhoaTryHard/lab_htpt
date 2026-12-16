"""Kiểm chứng output CLI từ TCP thật, thứ tự thông báo và nhánh báo lỗi."""

import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from session_proxy_lab.cli import main
from session_proxy_lab.harness import PROJECT_ROOT, Cluster
from session_proxy_lab.presentation import trace_lines


class PresentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="lab7-presentation-")
        cls.directory = Path(cls.temp.name)
        cls.command = [sys.executable, "-E", "-S", "-B", "-m", "session_proxy_lab"]
        cls.process = subprocess.run(
            [*cls.command, "demo", "--output-dir", str(cls.directory / "default")],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=90,
        )
        if cls.process.returncode:
            cls.temp.cleanup()
            raise AssertionError(cls.process.stdout + cls.process.stderr)
        cls.summary = json.loads(
            (cls.directory / "default/summary.json").read_text(encoding="utf-8")
        )

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_default_demo_covers_three_requirements_and_real_s3_wait(self):
        output = self.process.stdout
        self.assertEqual(
            list(self.summary["scenarios"]),
            ["slide38", "monotonic-reads", "wait-recovery"],
        )
        self.assertIn("CLIENT -> PROXY -> S1 / S2 / S3", output)
        self.assertEqual(output.count("=== PHAN"), 3)
        self.assertNotIn("cleanup=True", output)
        self.assertTrue(
            all(
                r["passed"] and r["cleanup_verified"] and all(r["nodes_ready"].values())
                for r in self.summary["scenarios"].values()
            )
        )
        evidence = self.summary["scenarios"]["wait-recovery"]["evidence"]
        self.assertEqual(evidence["read"]["server"], "S3")
        self.assertEqual(evidence["stale_vector"], [0, 0, 0])
        self.assertEqual(evidence["read"]["record"]["value"], "Alice")
        self.assertGreaterEqual(evidence["blocked_ms"], evidence["hold_ms"])
        self.assertTrue(evidence["still_waiting_after_delay"])
        self.assertEqual(evidence["read"]["fetched"], [])

    def test_visible_values_match_rpc_evidence(self):
        scenarios, output = self.summary["scenarios"], self.process.stdout
        for name, key in (
            ("slide38", "read"),
            ("monotonic-reads", "protected_read"),
            ("wait-recovery", "read"),
        ):
            with self.subTest(name=name):
                reply = scenarios[name]["evidence"][key]
                self.assertIn(
                    f"V_read={tuple(reply['V_read'])}, V_write={tuple(reply['V_write'])}",
                    output,
                )
                self.assertIn(repr(reply["record"]["value"]), output)
        self.assertEqual(
            scenarios["monotonic-reads"]["evidence"]["first"]["V_write"], [0, 0, 0]
        )

    def test_formatter_uses_payload_values_and_actual_fetch_source(self):
        evidence = copy.deepcopy(self.summary["scenarios"]["slide38"]["evidence"])
        evidence["write"]["write"]["value"] = "Carol"
        evidence["read"]["record"]["value"] = "Carol"
        evidence["read"]["fetched"][0]["source"] = "S3"
        rendered = "\n".join(trace_lines("slide38", evidence))
        self.assertNotIn("Alice", rendered)
        self.assertIn("Returns 'Carol'", rendered)
        self.assertIn("from S3 -> Applying to S2", rendered)

    def test_quiet_cli_is_one_json_document(self):
        result = subprocess.run(
            [
                *self.command,
                "demo",
                "--scenario",
                "slide38",
                "--quiet",
                "--output-dir",
                str(self.directory / "quiet"),
            ],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        summary = json.loads(result.stdout)
        self.assertTrue(summary["passed"])
        self.assertTrue(summary["scenarios"]["slide38"]["cleanup_verified"])
        self.assertNotIn("LAB 7 -", result.stdout)

    def test_header_precedes_verifier_and_failure_never_prints_pass(self):
        stream = io.StringIO()
        start_all = Cluster.start_all

        def start(cluster):
            self.assertIn("=== PHAN 1/1:", stream.getvalue())
            self.assertNotIn("[SYSTEM] San sang:", stream.getvalue())
            start_all(cluster)

        def fail(cluster):
            self.assertIn("=== PHAN 1/1:", stream.getvalue())
            self.assertIn("[SYSTEM] San sang:", stream.getvalue())
            self.assertTrue(cluster.call("PROXY", "PING")["ready"])
            raise AssertionError("Injected verification failure")

        directory = self.directory / "failure"
        with (
            patch.dict("session_proxy_lab.scenarios.SCENARIOS", {"slide38": fail}),
            patch.object(Cluster, "start_all", start),
            contextlib.redirect_stdout(stream),
        ):
            exit_code = main(
                ["demo", "--scenario", "slide38", "--output-dir", str(directory)]
            )
        self.assertEqual(exit_code, 1)
        self.assertIn("FAIL", stream.getvalue())
        self.assertNotIn("PASS", stream.getvalue())
        summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
        self.assertFalse(summary["passed"])
        self.assertEqual(
            summary["scenarios"]["slide38"]["error"], "Injected verification failure"
        )
        self.assertTrue(summary["scenarios"]["slide38"]["cleanup_verified"])
