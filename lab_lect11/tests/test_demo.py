import contextlib
import io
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
            console = io.StringIO()
            with contextlib.redirect_stdout(console):
                summary = run_demo(output=output)
            text = console.getvalue()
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
            self.assertIn("\n".join(SAMPLE_LINES), text)
            self.assertNotIn("PID=", text)
            self.assertLessEqual(len(text.splitlines()), 25)
            responses = summary["responses"]
            before, paid = responses[0]["body"], responses[1]["body"]
            for label, order in [("Trước Pay", before), ("Sau Pay", paid)]:
                for relation in ["pay", "cancel", "ship"]:
                    if relation in order["_links"]:
                        link = order["_links"][relation]
                        self.assertIn(
                            f"[HATEOAS] {label} ({order['status']}): {relation} "
                            f"{{method={link['method']}, href={link['href']}}}",
                            text,
                        )
            created = next(row for row in responses if row["event"]["status"] == 201)
            self.assertIn(
                f"id={created['body']['id']}; Location={created['headers']['location']}",
                text,
            )
            self.assertEqual(
                created["headers"]["location"],
                created["body"]["_links"]["self"]["href"],
            )
            updated = next(row for row in responses if row["event"]["method"] == "PUT")
            self.assertIn(f"customer={updated['body']['customer']}.", text)
            for row in responses:
                event = row["event"]
                if event["path"].endswith(("/cancel", "/ship")):
                    self.assertIn(f"_links={', '.join(row['body']['_links'])}.", text)
            self.assertIn("thiếu=401, sai chữ ký=401, hết hạn=401", text)
            self.assertIn("[OPENAPI] 3.0.3 YAML hợp lệ | File nộp: openapi.yaml", text)
            self.assertEqual(Path(summary["openapi"]["file"]), ROOT / "openapi.yaml")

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
            text = result.stdout.decode("utf-8").replace("\r\n", "\n")
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
            positions = [text.index(line) for line in SAMPLE_LINES]
            self.assertEqual(positions, sorted(positions))
            self.assertIn("[KẾT QUẢ] ĐẠT", text)
            self.assertNotIn("\ufffd", text)
            self.assertLessEqual(
                len([line for line in text.splitlines() if line.strip()]), 25
            )
            log_line = next(
                line for line in text.splitlines() if line.startswith("[LOG] ")
            )
            log_path = Path(log_line.removeprefix("[LOG] "))
            self.assertFalse(log_path.is_absolute())
            summary = json.loads((ROOT / log_path).read_text(encoding="utf-8"))
            self.assertTrue(summary["passed"] and summary["cleanup_verified"])
            self.assertIn("\n".join(SAMPLE_LINES), text)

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

    def test_failed_create_validation_does_not_print_success(self):
        from unittest.mock import patch

        from order_service_lab.contract import validate_response

        def reject_create(response, template, method):
            if response.status_code == 201:
                raise ValueError("Response contract failed")
            return validate_response(response, template, method)

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "failure"
            console = io.StringIO()
            with (
                contextlib.redirect_stdout(console),
                patch(
                    "order_service_lab.demo.validate_response",
                    side_effect=reject_create,
                ),
            ):
                with self.assertRaisesRegex(ValueError, "Response contract failed"):
                    run_demo(output=output)
            self.assertNotIn("201 Created", console.getvalue())
            self.assertIn("[KẾT QUẢ] CHƯA ĐẠT", console.getvalue())
            summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
            self.assertFalse(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])

    def test_presentation_handles_changed_link_urls_from_response(self):
        from order_service_lab.presentation import Presentation

        console = io.StringIO()
        order = {
            "status": "CREATED",
            "_links": {
                "pay": {"method": "POST", "href": "/api/v1/orders/907/custom-payment"}
            },
        }
        with contextlib.redirect_stdout(console):
            Presentation().links(order, "Trước Pay")
        self.assertIn(
            "method=POST, href=/api/v1/orders/907/custom-payment", console.getvalue()
        )
        self.assertNotIn("/102/", console.getvalue())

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
