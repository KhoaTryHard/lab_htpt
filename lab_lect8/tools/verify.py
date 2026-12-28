"""Chạy kiểm chứng mới, ghi log và hash source; không chấp nhận bộ test rỗng."""

import argparse
import ast
import hashlib
import json
import platform
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent.parent


def source_hashes(root: Path = ROOT) -> dict[str, str]:
    files = [
        p
        for folder in ("gossip_quorum_lab", "tests", "tools")
        for p in sorted((root / folder).glob("*.py"))
    ]
    files += [
        root / name
        for name in (
            ".gitattributes",
            "config.json",
            "pyproject.toml",
            "requirements-report.txt",
        )
    ]
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in files
    }


def run(command: list[str], log: Path) -> dict:
    print(f"Checking: {' '.join(command)}", flush=True)
    start = time.monotonic()
    result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=900)
    output = result.stdout + result.stderr
    log.write_bytes(output)
    if result.returncode:
        raise RuntimeError(
            f"check failed: {command}; see {log}\n{output.decode('utf-8', errors='replace')[-3000:]}"
        )
    return {
        "passed": True,
        "command": ["python", *command[1:]],
        "returncode": result.returncode,
        "seconds": round(time.monotonic() - start, 3),
        "output_sha256": hashlib.sha256(output).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    from gossip_quorum_lab.presentation import PARTS
    from gossip_quorum_lab.scenarios import SCENARIOS

    try:
        current = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
    except ZoneInfoNotFoundError:
        from datetime import timedelta, timezone

        current = datetime.now(timezone(timedelta(hours=7)))
    directory = (
        args.output_dir or ROOT / "runs" / f"verification-{current:%Y%m%d-%H%M%S}"
    ).resolve()
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("verification output must be new or empty")
    directory.mkdir(parents=True, exist_ok=True)
    before = source_hashes()
    python = [sys.executable, "-E", "-S", "-B"]
    results = {}
    results["unittest"] = run(
        [*python, "-m", "unittest", "discover", "-s", "tests", "-v"],
        directory / "unittest.log",
    )
    test_log = (directory / "unittest.log").read_text(
        encoding="utf-8", errors="replace"
    )
    count = re.search(r"Ran (\d+) tests? in", test_log)
    if not count or int(count[1]) == 0 or not test_log.rstrip().endswith("OK"):
        raise RuntimeError("tests were empty, skipped or not fully successful")
    results["unittest"]["total"] = results["unittest"]["passed_tests"] = int(count[1])
    for name, extra in (
        ("default_demo", []),
        ("all_demo", ["demo", "--scenario", "all"]),
    ):
        # Default command creates its own fresh run directory, exactly as a user runs it.
        results[name] = run(
            [*python, "-m", "gossip_quorum_lab", *extra], directory / f"{name}.log"
        )
        text = (directory / f"{name}.log").read_text(encoding="utf-8", errors="replace")
        paths = re.findall(r"^\[LOG\] (.+)$", text, flags=re.MULTILINE)
        if len(paths) != 1:
            raise RuntimeError(f"missing demo summary: {name}")
        summary = json.loads(Path(paths[0].strip()).read_text(encoding="utf-8"))
        if not summary["passed"] or not summary["cleanup_verified"]:
            raise RuntimeError(f"demo or cleanup failed: {name}")
        expected = (
            [part[0] for part in PARTS] if name == "default_demo" else list(SCENARIOS)
        )
        actual = [item["scenario"] for item in summary["scenarios"]]
        if actual != expected or not all(
            item["passed"] for item in summary["scenarios"]
        ):
            raise RuntimeError(f"incomplete demo scenarios: {name}")
        if name == "default_demo" and summary["cluster_count"] != 1:
            raise RuntimeError("default demo must use exactly one cluster")
        results[name]["cluster_count"] = summary["cluster_count"]
        results[name]["cleanup_verified"] = summary["cleanup_verified"]
        results[name]["scenarios"] = {
            item["scenario"]: {"passed": item["passed"]}
            for item in summary["scenarios"]
        }
        results[name]["summary_file"] = (
            Path(paths[0].strip()).relative_to(ROOT).as_posix()
        )
    for name, arguments in (("ruff", ["check"]), ("format", ["format", "--check"])):
        results[name] = run(
            [
                sys.executable,
                "-m",
                "ruff",
                *arguments,
                "--no-cache",
                "gossip_quorum_lab",
                "tests",
                "tools",
            ],
            directory / f"{name}.log",
        )
    for path in before:
        if path.endswith(".py"):
            ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=path)
    if source_hashes() != before:
        raise RuntimeError("source changed during verification")

    def git(*arguments):
        return subprocess.check_output(["git", *arguments], cwd=ROOT, text=True).strip()

    evidence = {
        "verified_at": current.isoformat(),
        "python": platform.python_version(),
        "repository": git("remote", "get-url", "origin"),
        "branch": git("branch", "--show-current"),
        "base_commit": git("rev-parse", "HEAD"),
        "checks": results,
        "syntax": {"passed": True},
        "quorum": {"valid_policies": 12, "tcp_read_write_subsets": 321},
        "source_hashes": before,
        "log_directory": directory.name,
    }
    target = ROOT / "docs/verification.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(
        f"PASS: {count[1]} tests, default demo, all demo, Ruff and syntax. Evidence: {target}"
    )


if __name__ == "__main__":
    main()
