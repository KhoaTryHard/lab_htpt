"""Chạy unittest và demo TCP; lưu bằng chứng đi kèm hash source."""

import platform
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from support import (
    ROOT,
    export_evidence,
    run_tests,
    source_hashes,
    verify_demo,
    write_json,
)


def main():
    before = source_hashes()
    count, transcript = run_tests()
    with tempfile.TemporaryDirectory(prefix="lab12-verify-") as temp:
        run = Path(temp) / "demo"
        verify_demo(run)
        if before != source_hashes():
            raise RuntimeError("Source changed during verification")
        export_evidence(run)
        (ROOT / "docs/evidence/test-output.txt").write_text(
            transcript, encoding="utf-8", newline="\n"
        )
    write_json(
        ROOT / "docs/verification.json",
        {
            "passed": True,
            "verified_at_utc": datetime.now(UTC).isoformat(),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "test_count": count,
            "demo_passed": True,
            "cleanup_verified": True,
            "source_hashes": before,
            "demo_evidence": "docs/evidence/demo",
        },
    )
    print(f"PASS: {count} tests; four-process TCP demo; cleanup; source hashes")
    print(ROOT / "docs/verification.json")


if __name__ == "__main__":
    main()
