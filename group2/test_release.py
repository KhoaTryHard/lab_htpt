"""Check Git bytes as well as the local checkout before publishing."""

import hashlib
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_verified_sources_match_checkout_and_git_index(self):
        for n in (8, 9, 10, 11, 12):
            lab = ROOT / f"lab_lect{n}"
            hashes = json.loads((lab / "docs/verification.json").read_bytes())[
                "source_hashes"
            ]
            self.assertTrue(hashes)
            for name, wanted in hashes.items():
                with self.subTest(lab=n, name=name):
                    path = lab / name
                    index = subprocess.check_output(
                        ["git", "show", ":" + path.relative_to(ROOT).as_posix()],
                        cwd=ROOT,
                    )
                    self.assertEqual(hashlib.sha256(index).hexdigest(), wanted)
                    self.assertEqual(path.read_bytes(), index)

    def test_public_evidence_has_no_local_paths_or_tokens(self):
        for lab in ROOT.glob("lab_lect*"):
            for path in (lab / "docs").rglob("*"):
                if (
                    path.suffix in {".json", ".jsonl", ".txt", ".log"}
                    and path.is_file()
                ):
                    self.assertIsNone(
                        re.search(
                            rb"(?i)[a-z]:[\\/]+(?:Users|University)[\\/]|eyJ[\w-]+\.[\w-]+\.[\w-]+|-----BEGIN [A-Z ]*PRIVATE KEY-----",
                            path.read_bytes(),
                        ),
                        str(path),
                    )
        report = json.loads(
            (ROOT / "lab_lect10/docs/submission-verification.json").read_bytes()
        )
        self.assertNotIn("install_output", report)
        self.assertTrue(report["runtime_dependencies_verified"])
