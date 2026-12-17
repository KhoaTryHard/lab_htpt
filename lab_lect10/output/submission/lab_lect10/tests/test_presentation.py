import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from secure_group_lab.demo import require_delivery
from secure_group_lab.presentation import SLIDE_LINES


class PresentationTests(unittest.TestCase):
    def test_wrong_plaintext_or_recipient_must_fail_validation(self):
        correct = {
            "ok": True,
            "dispatched": True,
            "recipients": [1, 2],
            "received": {"1": "hello", "2": "hello"},
        }
        require_delivery(correct, [1, 2], "hello")
        for field, replacement in (
            ("received", {"1": "hello", "2": "wrong"}),
            ("received", {"1": "hello", "3": "hello"}),
            ("recipients", [1, 3]),
            ("recipients", [1, 1, 2]),
        ):
            with self.subTest(field=field, replacement=replacement):
                bad = copy.deepcopy(correct)
                bad[field] = replacement
                with self.assertRaises(AssertionError):
                    require_delivery(bad, [1, 2], "hello")

    def test_default_cli_and_quiet_json_saved_results(self):
        with tempfile.TemporaryDirectory() as directory:
            for quiet in (False, True):
                path = Path(directory) / ("quiet" if quiet else "default")
                command = [
                    sys.executable,
                    "-m",
                    "secure_group_lab",
                    "demo",
                    "--output-dir",
                    str(path),
                ]
                if quiet:
                    command.append("--quiet")
                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=60,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stderr, "")
                summary = json.loads(
                    (path / "summary.json").read_text(encoding="utf-8")
                )
                self.assertTrue(summary["passed"])
                lines = (path / "console.txt").read_text(encoding="utf-8").splitlines()
                self.assertEqual(
                    [line for line in lines if line in SLIDE_LINES], list(SLIDE_LINES)
                )
                self.assertLessEqual(len(lines), 24)
                self.assertIn("summary.txt", lines[-1])
                text = (path / "summary.txt").read_text(encoding="utf-8")
                self.assertIn("Kết quả: ĐẠT", text)
                self.assertIn("[1, 2, 3, 4, 5, 6, 8]", text)
                self.assertNotIn('ciphertext":', text)
                self.assertNotIn(str(path.resolve()), text)
                if quiet:
                    self.assertEqual(json.loads(result.stdout), summary)
                else:
                    self.assertEqual(len(result.stdout.splitlines()), len(lines))
                    self.assertIn(str((path / "summary.txt").resolve()), result.stdout)
