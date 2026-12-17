import hashlib
import tempfile
import unittest
from pathlib import Path

from tools.common import replace_evidence, save_json, validate_manifest


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "source.py").write_bytes(b"print('lab10')\n")
        self.manifest = {
            "source.py": hashlib.sha256(
                (self.root / "source.py").read_bytes()
            ).hexdigest()
        }
        self.save()

    def save(self):
        save_json(self.root / "SHA256SUMS.json", self.manifest)

    def test_accepts_exact_files_and_hashes(self):
        self.assertEqual(validate_manifest(self.root), self.manifest)

    def test_rejects_unlisted_file(self):
        (self.root / "leftover.txt").write_text("old run", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unexpected files"):
            validate_manifest(self.root)

    def test_rejects_missing_file(self):
        (self.root / "source.py").unlink()
        with self.assertRaisesRegex(ValueError, "Missing files"):
            validate_manifest(self.root)

    def test_rejects_changed_content(self):
        (self.root / "source.py").write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Hash mismatch"):
            validate_manifest(self.root)

    def test_rejects_path_escape_and_noncanonical_names(self):
        for name in (
            "../outside.txt",
            "/absolute.txt",
            "C:/outside.txt",
            "nested/../source.py",
            "a\\source.py",
        ):
            with self.subTest(name=name):
                self.manifest = {name: "0" * 64}
                self.save()
                with self.assertRaisesRegex(ValueError, "Invalid manifest path"):
                    validate_manifest(self.root)

    def test_rejects_empty_manifest_and_invalid_digest(self):
        for value in ({}, {"source.py": "invalid"}, {"SHA256SUMS.json": "0" * 64}):
            with self.subTest(value=value):
                self.manifest = value
                self.save()
                with self.assertRaises(ValueError):
                    validate_manifest(self.root)


class EvidencePublicationTests(unittest.TestCase):
    def test_new_evidence_replaces_all_old_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            staged = root / "tmp/staged"
            staged.mkdir(parents=True)
            (staged / "summary.txt").write_text("new", encoding="utf-8")
            target = root / "docs/evidence"
            target.mkdir(parents=True)
            (target / "old-log.txt").write_text("stale", encoding="utf-8")
            replace_evidence(staged, root)
            self.assertEqual([p.name for p in target.iterdir()], ["summary.txt"])
            self.assertEqual(
                (target / "summary.txt").read_text(encoding="utf-8"), "new"
            )

    def test_refuses_publication_from_source_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "secure_group_lab"
            source.mkdir()
            with self.assertRaises(ValueError):
                replace_evidence(source, root)
            self.assertTrue(source.is_dir())
