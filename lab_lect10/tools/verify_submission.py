"""Kiểm chứng bộ xuất trong venv mới, không dùng source hoặc dependency ngoài bộ nộp."""

import argparse
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from common import ROOT, configure_utf8, digest, read_json, run, save_json, test_count


def main():
    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", type=Path, required=True)
    args = parser.parse_args()
    submission = args.submission.resolve()
    manifest = read_json(submission / "SHA256SUMS.json")
    for name, expected in manifest.items():
        target = (submission / name).resolve()
        if not target.is_relative_to(submission) or digest(target) != expected:
            raise RuntimeError(f"Manifest mismatch: {name}")
    # README trong bộ nộp chỉ được dẫn đến tài liệu thực sự đã đóng gói.
    for reference in re.findall(
        r"\]\(([^)]+)\)", (submission / "README.md").read_text(encoding="utf-8")
    ):
        if not (submission / reference).is_file():
            raise RuntimeError(f"README link missing: {reference}")
    with tempfile.TemporaryDirectory(prefix="lab10-standalone-") as temporary:
        temporary = Path(temporary)
        environment = temporary / "venv"
        run([sys.executable, "-m", "venv", str(environment)])
        python = environment / (
            "Scripts/python.exe" if os.name == "nt" else "bin/python"
        )
        print("Installing runtime in a fresh venv...", flush=True)
        install = run(
            [str(python), "-m", "pip", "install", "-r", "requirements.txt"],
            cwd=submission,
        )
        tests = run(
            [
                str(python),
                "-W",
                "default::ResourceWarning",
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-v",
            ],
            cwd=submission,
        )
        count = test_count(tests)
        run(
            [
                str(python),
                "-m",
                "secure_group_lab",
                "demo",
                "--scenario",
                "all",
                "--output-dir",
                str(temporary / "demo"),
            ],
            cwd=submission,
        )
        demo = read_json(temporary / "demo/summary.json")
        if (
            not demo["passed"]
            or not demo["cleanup"]["ok"]
            or not demo["outside_cleanup"]["ok"]
        ):
            raise RuntimeError("Standalone demo failed")
        console = (temporary / "demo/console.txt").read_text(encoding="utf-8")
        if len(console.splitlines()) > 24 or str(temporary) in console:
            raise RuntimeError("Standalone console too long or uses temporary paths")
        run([str(python), "-m", "pip", "check"], cwd=submission)
    files = {
        name: expected
        for name, expected in manifest.items()
        if name != "evidence/standalone-verification.json"
    }
    evidence = {
        "passed": True,
        "verified_at": datetime.now(UTC).isoformat(),
        "fresh_venv": True,
        "tests": count,
        "demo": demo,
        "files": files,
        "install_output": install,
        "test_output": tests,
        "console": console,
    }
    # Bằng chứng cho bộ nguồn nơi gọi công cụ; bộ xuất được kiểm tra giữ nguyên hash.
    save_json(ROOT / "docs/submission-verification.json", evidence)
    print(f"PASS standalone: {count} tests and full TCP demo; all checksums match.")


if __name__ == "__main__":
    main()
