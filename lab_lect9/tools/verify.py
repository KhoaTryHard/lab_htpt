"""Nghiem thu source hien tai; ghi ket qua that va hash, khong nhan test rong."""

import ast
import hashlib
import json
import platform
import re
import secrets
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXED_FILES = (
    ".gitattributes",
    ".gitignore",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-report.txt",
    "README.md",
    "docs/design-report.md",
    "docs/sample-traces.md",
)


def source_hashes(root=ROOT):
    files = [root / name for name in FIXED_FILES]
    for folder in ("secure_rpc_lab", "tests", "tools"):
        files.extend(sorted((root / folder).glob("*.py")))
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in files
    }


def configure_utf8():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def run(command, log):
    print("Checking: " + " ".join(command), flush=True)
    start = time.monotonic()
    result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=300)
    data = result.stdout + result.stderr
    log.write_bytes(data)
    if result.returncode:
        raise RuntimeError(
            f"check failed; see {log}\n{data.decode('utf-8', errors='replace')[-2500:]}"
        )
    return {
        "passed": True,
        "command": command,
        "returncode": 0,
        "seconds": round(time.monotonic() - start, 3),
        "output_sha256": hashlib.sha256(data).hexdigest(),
    }


def test_count(text):
    count = re.search(r"Ran (\d+) tests? in", text)
    if (
        not count
        or int(count[1]) == 0
        or "skipped=" in text
        or not text.rstrip().endswith("OK")
    ):
        raise RuntimeError("empty, skipped, or unsuccessful test suite")
    return int(count[1])


def scan_keys(directories):
    checked = 0
    for directory in directories:
        keyfiles = list(directory.rglob("*.key"))
        from base64 import b64decode

        patterns = []
        for path in keyfiles:
            encoded = path.read_bytes().strip()
            patterns.extend((encoded, b64decode(encoded).hex().encode()))
        for path in directory.rglob("*"):
            if path.is_file() and path.suffix in (".jsonl", ".log", ".json"):
                data = path.read_bytes()
                if any(pattern in data for pattern in patterns):
                    raise RuntimeError(f"secret key found in log/result: {path}")
                checked += 1
    return {"passed": True, "files_checked": checked, "long_term_keys_absent": True}


def main():
    configure_utf8()
    current = datetime.now(timezone(timedelta(hours=7)))
    directory = ROOT / "runs" / f"verify-{current:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    directory.mkdir(parents=True)
    before = source_hashes()
    python = [sys.executable, "-X", "utf8", "-E", "-B"]
    checks = {}
    checks["tests"] = run(
        [*python, "-m", "unittest", "discover", "-s", "tests", "-v"],
        directory / "tests.log",
    )
    checks["tests"]["total"] = test_count(
        (directory / "tests.log").read_text(encoding="utf-8", errors="replace")
    )
    checks["default_demo"] = run(
        [*python, "-m", "secure_rpc_lab"], directory / "default-demo.log"
    )
    default_text = (directory / "default-demo.log").read_text(encoding="utf-8")
    presentation_lines = len(
        [line for line in default_text.splitlines() if line.strip()]
    )
    if "\ufffd" in default_text or presentation_lines > 30:
        raise RuntimeError(
            "default presentation must be valid UTF-8 and at most 30 nonempty lines"
        )
    checks["presentation"] = {
        "passed": True,
        "encoding": "utf-8",
        "nonempty_lines": presentation_lines,
        "line_limit": 30,
    }
    summaries = re.findall(r"^\[LOG\] (.+)$", default_text, re.MULTILINE)
    if len(summaries) != 1:
        raise RuntimeError("missing default demo summary")
    default_path = Path(summaries[0].strip())
    all_path = directory / "all-demo"
    checks["all_demo"] = run(
        [
            *python,
            "-m",
            "secure_rpc_lab",
            "demo",
            "--scenario",
            "all",
            "--quiet",
            "--output-dir",
            str(all_path),
        ],
        directory / "all-demo.log",
    )
    sys.path.insert(0, str(ROOT))
    from secure_rpc_lab.scenarios import DEFAULT_SCENARIOS, SCENARIOS

    for name, path, expected in (
        ("default_demo", default_path, list(DEFAULT_SCENARIOS)),
        ("all_demo", all_path / "summary.json", list(SCENARIOS)),
    ):
        summary = json.loads(path.read_text(encoding="utf-8"))
        if not summary["passed"] or not summary["cleanup_verified"]:
            raise RuntimeError(f"{name} failed or cleanup incomplete")
        if (
            summary["cluster_count"] != 1
            or len(set(summary["startup"]["process_ids"].values())) != 3
        ):
            raise RuntimeError("expected one cluster of three application processes")
        if [s["scenario"] for s in summary["scenarios"]] != expected or not all(
            s["passed"] for s in summary["scenarios"]
        ):
            raise RuntimeError("incomplete scenario coverage")
        checks[name].update(
            scenarios=expected,
            cleanup_verified=True,
            process_ids=summary["startup"]["process_ids"],
            summary_file=str(path),
        )
    for name, args in (
        ("lint", ["check", "--no-cache"]),
        ("format", ["format", "--check", "--no-cache"]),
    ):
        checks[name] = run(
            [*python, "-m", "ruff", *args, "secure_rpc_lab", "tests", "tools"],
            directory / f"{name}.log",
        )
    checks["dependencies"] = run(
        [*python, "-m", "pip", "check"], directory / "pip-check.log"
    )
    for name in before:
        if name.endswith(".py"):
            ast.parse((ROOT / name).read_text(encoding="utf-8"), filename=name)
    checks["syntax"] = {"passed": True}
    checks["key_scan"] = scan_keys([default_path.parent, all_path])
    if source_hashes() != before:
        raise RuntimeError("source changed during verification")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    import cryptography

    evidence = {
        "passed": True,
        "verified_at": current.isoformat(),
        "python": platform.python_version(),
        "cryptography": cryptography.__version__,
        "repository": git("remote", "get-url", "origin"),
        "branch": git("branch", "--show-current"),
        "base_commit": git("rev-parse", "HEAD"),
        "checks": checks,
        "source_hashes": before,
        "log_directory": str(directory),
    }
    target = ROOT / "docs/verification.json"
    target.write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        f"PASS: {checks['tests']['total']} tests, default + seven scenarios, lint/format/syntax/dependencies/key scan. {target}"
    )


if __name__ == "__main__":
    main()
