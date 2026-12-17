import copy
import json
import tempfile
import unittest
from pathlib import Path

from dfs_lab.demo import validate_recovery
from dfs_lab.harness import ROOT
from tools.support import CERTIFICATE, check_manifest, file_hash, submission_files


class SubmissionTests(unittest.TestCase):
    def test_evidence_export_copies_only_portable_required_files(self):
        from tools.support import EVIDENCE_FILES, export_evidence

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / "run"
            project = root / "project"
            for relative in (
                *EVIDENCE_FILES,
                "cluster/address.json",
                "cluster/final-status.json",
                "cluster/storage/DataNode_1/chunk_1.bin",
                "SERVER.stderr.log",
            ):
                path = run / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(relative.encode())
            old = project / "docs/evidence/demo/obsolete.bin"
            old.parent.mkdir(parents=True)
            old.write_bytes(b"old")
            export_evidence(run, project)
            target = project / "docs/evidence/demo"
            actual = {
                p.relative_to(target).as_posix()
                for p in target.rglob("*")
                if p.is_file()
            }
            self.assertEqual(actual, set(EVIDENCE_FILES))
            for relative in EVIDENCE_FILES:
                self.assertEqual(
                    (target / relative).read_bytes(), (run / relative).read_bytes()
                )
            self.assertTrue((run / "cluster/storage/DataNode_1/chunk_1.bin").exists())

    def test_incomplete_run_does_not_replace_previous_evidence(self):
        from tools.support import export_evidence

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            previous = root / "project/docs/evidence/demo/console.txt"
            previous.parent.mkdir(parents=True)
            previous.write_bytes(b"previous verified evidence")
            with self.assertRaises(FileNotFoundError):
                export_evidence(root / "missing-run", root / "project")
            self.assertEqual(previous.read_bytes(), b"previous verified evidence")

    def test_export_selection_excludes_old_certificate_and_runtime_artifacts(self):
        names = {path.relative_to(ROOT).as_posix() for path in submission_files()}
        self.assertNotIn(CERTIFICATE, names)
        self.assertFalse(
            any(
                "/storage/" in name
                or name.endswith("address.json")
                or name.endswith("final-status.json")
                for name in names
            )
        )
        self.assertIn("docs/evidence/demo/cluster/before-failure.json", names)
        self.assertIn("docs/evidence/demo/cluster/after-failure.json", names)
        self.assertEqual(len([name for name in names if name.endswith(".jsonl")]), 4)
        self.assertIn("output/pdf/lab12-design-report.pdf", names)

    def test_manifest_allows_generated_runs_and_cache_but_detects_modified_source(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder / "dfs_lab/client.py"
            source.parent.mkdir()
            source.write_text("original\n", encoding="utf-8")
            manifest = {"dfs_lab/client.py": file_hash(source)}
            (folder / "SHA256SUMS.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            for relative in (
                "runs/demo/summary.json",
                "dfs_lab/__pycache__/client.pyc",
                ".ruff_cache/content",
            ):
                path = folder / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"generated")
            self.assertEqual(check_manifest(folder), manifest)
            source.write_text("modified\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "checksum mismatch"):
                check_manifest(folder)

    def test_manifest_detects_unlisted_source_file(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "SHA256SUMS.json").write_text("{}", encoding="utf-8")
            (folder / "unexpected.py").write_text("unexpected", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "file list"):
                check_manifest(folder)

    def test_recovery_report_must_cover_each_chunk_once(self):
        chunks = [{"id": 1}, {"id": 2}]
        repairs = [
            {
                "chunk_id": i,
                "source": "DataNode_1",
                "target": "DataNode_3",
                "restored": True,
            }
            for i in (1, 2)
        ]
        valid = {"repairs": repairs, "under_replicated": []}
        validate_recovery(chunks, valid)
        invalid = []
        missing = copy.deepcopy(valid)
        missing["repairs"].pop()
        invalid.append(missing)
        duplicate = copy.deepcopy(valid)
        duplicate["repairs"][1] = duplicate["repairs"][0].copy()
        invalid.append(duplicate)
        under = copy.deepcopy(valid)
        under["under_replicated"] = [2]
        invalid.append(under)
        unverified = copy.deepcopy(valid)
        unverified["repairs"][0]["restored"] = False
        invalid.append(unverified)
        for report in invalid:
            with self.subTest(report=report), self.assertRaises(AssertionError):
                validate_recovery(chunks, report)
