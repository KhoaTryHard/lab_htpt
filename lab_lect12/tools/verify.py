"""Chạy unittest và demo TCP; lưu bằng chứng đi kèm hash source."""

import platform
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime

from support import ROOT, source_hashes, write_json


def main():
    before = source_hashes()
    prefix = [sys.executable, "-E", "-S", "-B"]
    result = subprocess.run(prefix + ["-m", "unittest", "discover", "-s", "tests", "-v"],
                            cwd=ROOT, capture_output=True, encoding="utf-8", timeout=90)
    transcript = result.stdout + result.stderr
    match = re.search(r"Ran (\d+) tests?", transcript)
    count = int(match[1]) if match else 0
    if result.returncode or not count:
        print(transcript)
        raise SystemExit("Tests failed, timed out or no tests were discovered")
    with tempfile.TemporaryDirectory(prefix="lab12-verify-") as temp:
        from pathlib import Path

        run = Path(temp) / "demo"
        demo = subprocess.run(prefix + ["-m", "dfs_lab", "demo", "--quiet", "--output-dir", str(run)],
                              cwd=ROOT, capture_output=True, encoding="utf-8", timeout=30)
        if demo.returncode:
            raise RuntimeError(demo.stdout + demo.stderr)
        import json

        summary = json.loads(demo.stdout)
        if not summary["passed"] or not summary["cleanup_verified"]:
            raise RuntimeError("Demo or cleanup failed")
        if before != source_hashes():
            raise RuntimeError("Source changed during verification")
        evidence = ROOT / "docs/evidence"
        evidence.mkdir(parents=True, exist_ok=True)
        target = (evidence / "demo").resolve()
        # Chỉ thay đúng thư mục bằng chứng sinh ra, trong lab hiện tại.
        if target.parent != evidence.resolve() or not target.is_relative_to(ROOT.resolve()):
            raise RuntimeError("Invalid evidence directory")
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(run, target, ignore=shutil.ignore_patterns("*.stderr.log"))
        (evidence / "test-output.txt").write_text(transcript, encoding="utf-8")
    write_json(ROOT / "docs/verification.json", {
        "passed": True, "verified_at_utc": datetime.now(UTC).isoformat(),
        "python": platform.python_version(), "platform": platform.platform(),
        "test_count": count, "demo_passed": True, "cleanup_verified": True,
        "source_hashes": before, "demo_evidence": "docs/evidence/demo",
    })
    print(f"PASS: {count} tests; four-process TCP demo; cleanup; source hashes")
    print(ROOT / "docs/verification.json")


if __name__ == "__main__":
    main()
