"""Kiểm tra manifest, chạy demo và tests trong bộ nộp với site-packages bị tắt."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from support import ROOT, file_hash, source_hashes, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", type=Path, default=ROOT / "output/submission/lab_lect12")
    args = parser.parse_args()
    folder = args.submission.resolve()
    manifest = json.loads((folder / "SHA256SUMS.json").read_text(encoding="utf-8"))
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()
              and "__pycache__" not in p.parts and p.name != "SHA256SUMS.json"}
    if actual != set(manifest):
        raise RuntimeError("Submission file list does not match manifest")
    for name, expected in manifest.items():
        path = (folder / name).resolve()
        if not path.is_relative_to(folder) or file_hash(path) != expected:
            raise RuntimeError(f"Submission checksum mismatch: {name}")
    prefix = [sys.executable, "-E", "-S", "-B"]
    tests = subprocess.run(prefix + ["-m", "unittest", "discover", "-s", "tests", "-v"],
                           cwd=folder, capture_output=True, encoding="utf-8", timeout=90)
    match = re.search(r"Ran (\d+) tests?", tests.stderr + tests.stdout)
    count = int(match[1]) if match else 0
    if tests.returncode or not count:
        raise RuntimeError(tests.stdout + tests.stderr)
    with tempfile.TemporaryDirectory(prefix="lab12-submission-") as temp:
        demo = subprocess.run(prefix + ["-m", "dfs_lab", "demo", "--quiet", "--output-dir",
                                       str(Path(temp) / "demo")], cwd=folder,
                              capture_output=True, encoding="utf-8", timeout=30)
        if demo.returncode:
            raise RuntimeError(demo.stdout + demo.stderr)
        summary = json.loads(demo.stdout)
    if not summary["passed"] or not summary["cleanup_verified"]:
        raise RuntimeError("Standalone demo failed")
    report = {"passed": True, "verified_at_utc": datetime.now(UTC).isoformat(),
              "submission": str(folder), "manifest_file_count": len(manifest),
              "manifest_verified": True,
              "test_count": count, "demo_passed": True, "cleanup_verified": True,
              "source_hashes": source_hashes(folder), "site_packages_disabled": True}
    # Bổ sung chứng nhận sau kiểm tra, rồi đưa chính file đó vào manifest.
    # Chứng nhận không chứa hash manifest để tránh tham chiếu vòng.
    certificate = folder / "docs/submission-verification.json"
    write_json(certificate, report)
    manifest["docs/submission-verification.json"] = file_hash(certificate)
    write_json(folder / "SHA256SUMS.json", manifest)
    write_json(ROOT / "docs/submission-verification.json", report)
    print(f"PASS: standalone manifest ({len(manifest)} files), {count} tests, TCP demo, cleanup")


if __name__ == "__main__":
    main()
