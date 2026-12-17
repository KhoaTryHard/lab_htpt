import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from order_service_lab.demo import SAMPLE_LINES, run_demo
from order_service_lab.harness import ROOT, Service


class DemoTests(unittest.TestCase):
    def test_live_full_demo_and_exact_slide_trace(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "full"
            summary = run_demo(output=output, quiet=True)
            self.assertTrue(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])
            self.assertFalse(summary["forced_stop"])
            self.assertEqual(
                summary["checks"],
                ["slide39", "crud_hateoas", "errors_jwt", "openapi30"],
            )
            self.assertEqual(
                [row["event"]["console"] for row in summary["responses"][:3]],
                list(SAMPLE_LINES),
            )
            self.assertEqual(summary["responses"][3]["body"]["status"], "PAID")
            self.assertEqual(
                json.loads((output / "summary.json").read_text(encoding="utf-8")),
                summary,
            )
            server_lines = (
                (output / "server/server.log").read_text(encoding="utf-8").splitlines()
            )
            for line in SAMPLE_LINES:
                self.assertIn(line, server_lines)

    def test_cli_default_utf8_under_legacy_environment(self):
        with tempfile.TemporaryDirectory():
            environment = os.environ.copy()
            environment["PYTHONIOENCODING"] = "cp1252"
            result = subprocess.run(
                [sys.executable, "-m", "order_service_lab"],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                timeout=60,
            )
            text = result.stdout.decode("utf-8")
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
            positions = [text.index(line) for line in SAMPLE_LINES]
            self.assertEqual(positions, sorted(positions))
            self.assertIn("[KẾT QUẢ] ĐẠT", text)
            self.assertNotIn("\ufffd", text)
            self.assertLessEqual(
                len([line for line in text.splitlines() if line.strip()]), 25
            )

    def test_slide_only_quiet_cli_and_unicode_path(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-m",
                    "order_service_lab",
                    "demo",
                    "--scenario",
                    "slide39",
                    "--quiet",
                    "--output-dir",
                    str(Path(directory) / "Bài nộp"),
                ],
                cwd=ROOT,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
            self.assertEqual(len(result.stdout.splitlines()), 1)
            summary = json.loads(result.stdout)
            self.assertTrue(summary["passed"] and summary["cleanup_verified"])
            self.assertEqual(summary["checks"], ["slide39", "openapi30"])

    def test_cleanup_on_scenario_exception(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Service(Path(directory) / "server")
            with self.assertRaisesRegex(RuntimeError, "test failure"):
                with service:
                    raise RuntimeError("test failure")
            self.assertTrue(service.cleanup_verified)
            self.assertFalse(service.forced_stop)

    def test_keyboard_interrupt_cleanup_and_failure_summary(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "interrupt"
            with patch(
                "order_service_lab.demo.validate_response",
                side_effect=KeyboardInterrupt,
            ):
                with self.assertRaises(KeyboardInterrupt):
                    run_demo(output=output, quiet=True)
            summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
            self.assertFalse(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            marker = output / "keep.txt"
            marker.write_text("keep", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                run_demo(output=output, quiet=True)
            self.assertEqual(marker.read_text(), "keep")

    def test_init_token_and_export_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "runtime.json"
            output = Path(directory) / "export.yaml"

            def call(*args):
                return subprocess.run(
                    [sys.executable, "-X", "utf8", "-m", "order_service_lab", *args],
                    cwd=ROOT,
                    capture_output=True,
                    timeout=20,
                )

            self.assertEqual(call("init", "--config", str(config)).returncode, 0)
            self.assertNotEqual(call("init", "--config", str(config)).returncode, 0)
            token = call("token", "--config", str(config))
            self.assertEqual(token.returncode, 0)
            self.assertEqual(token.stdout.count(b"."), 2)
            self.assertEqual(
                call("export-openapi", "--output", str(output)).returncode, 0
            )
            self.assertTrue(
                output.read_text(encoding="utf-8").startswith("openapi: 3.0.3")
            )
