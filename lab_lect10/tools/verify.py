"""Chạy kiểm chứng, lưu output thật và khóa bằng chứng với hash source."""

import importlib.metadata
import platform
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from common import (
    ROOT,
    configure_utf8,
    digest,
    read_json,
    replace_evidence,
    run,
    save_json,
    source_hashes,
    test_count,
)


def main():
    configure_utf8()
    (ROOT / "tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "tmp", prefix="evidence-") as staging:
        staged = Path(staging)
        evidence = verify(staged)
        replace_evidence(staged)
    evidence["evidence_hashes"] = {
        p.relative_to(ROOT).as_posix(): digest(p)
        for p in sorted((ROOT / "docs/evidence").rglob("*"))
        if p.is_file()
    }
    save_json(ROOT / "docs/verification.json", evidence)
    print(
        f"PASS: {evidence['checks']['tests']['total']} runtime tests, "
        f"{evidence['checks']['tool_tests']['total']} tool tests, two demos, lint/format, "
        "dependencies, secrecy and cleanup."
    )


def verify(target):
    from secure_group_lab.lkh import KeyTree

    initial_hashes = source_hashes()
    checks = {}
    commands = {
        "tests": [
            sys.executable,
            "-W",
            "default::ResourceWarning",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-v",
        ],
        "tool_tests": [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            "tools/tests",
            "-v",
        ],
        "lint": [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "secure_group_lab",
            "tests",
            "tools",
        ],
        "format": [
            sys.executable,
            "-m",
            "ruff",
            "format",
            "--check",
            "secure_group_lab",
            "tests",
            "tools",
        ],
        "dependencies": [sys.executable, "-m", "pip", "check"],
    }
    for name, command in commands.items():
        print(f"Checking {name}...", flush=True)
        output = run(command)
        (target / f"{name}.txt").write_text(output, encoding="utf-8", newline="\n")
        checks[name] = {"passed": True}
        if name in ("tests", "tool_tests"):
            checks[name]["total"] = test_count(output)
    (ROOT / "tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "tmp", prefix="verify-") as temporary:
        for scenario in ("slide39", "all"):
            print(f"Checking demo {scenario}...", flush=True)
            output_dir = Path(temporary) / scenario
            run(
                [
                    sys.executable,
                    "-m",
                    "secure_group_lab",
                    "demo",
                    "--scenario",
                    scenario,
                    "--output-dir",
                    str(output_dir),
                ]
            )
            result = read_json(output_dir / "summary.json")
            if (
                not result["passed"]
                or not result["cleanup"]["ok"]
                or not result["outside_cleanup"]["ok"]
            ):
                raise RuntimeError(f"Demo {scenario} failed")
            shutil.copytree(output_dir, target / scenario)
            console = (output_dir / "console.txt").read_text(encoding="utf-8")
            if len(console.splitlines()) > 24 or str(output_dir) in console:
                raise RuntimeError("Console too long or contains temporary paths")
            if not (target / scenario / "summary.txt").is_file():
                raise RuntimeError("Readable summary missing")
            checks[scenario] = {
                "passed": True,
                "join_blocks": result["checks"]["join"]["block_count"],
                "leave_blocks": result["checks"]["leave"]["block_count"],
                "cleanup": result["cleanup"]["ok"],
            }
    complexity = []
    for n in (8, 16, 32, 64):
        tree = KeyTree(n)
        left, joined = tree.leave(3), tree.join(3)
        row = {
            "N": n,
            "height": tree.height,
            "join_blocks": len(joined.blocks),
            "leave_blocks": len(left.blocks),
            "keys_per_member": len(tree.holdings(3)),
        }
        if row["join_blocks"] != tree.height or row["leave_blocks"] != 2 * tree.height:
            raise RuntimeError("Rekey complexity mismatch")
        complexity.append(row)
    # Chỉ ciphertext và fingerprint được phép xuất, không có bản ghi New_KEK plaintext.
    for path in target.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            if any(
                marker in text
                for marker in (
                    '"New_KEK"',
                    '"credential"',
                    '"credentials"',
                    "BEGIN PRIVATE KEY",
                )
            ):
                raise RuntimeError(f"Unexpected secret field in evidence: {path}")
    if source_hashes() != initial_hashes:
        raise RuntimeError("Source changed during verification")
    evidence = {
        "passed": True,
        "verified_at": datetime.now(UTC).isoformat(),
        "python": platform.python_version(),
        "cryptography": importlib.metadata.version("cryptography"),
        "checks": checks,
        "complexity": complexity,
        "source_hashes": initial_hashes,
        "secret_scan": "passed",
    }
    return evidence


if __name__ == "__main__":
    main()
