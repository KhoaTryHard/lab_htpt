"""Chay ban xuat trong ban sao va venv moi, khong lam ban thu muc nop."""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import ROOT, configure_utf8, source_hashes, test_count


def main():
    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", type=Path, required=True)
    args = parser.parse_args()
    submission = args.submission.resolve()
    manifest = json.loads((submission / "SHA256SUMS.json").read_text(encoding="utf-8"))
    for name, digest in manifest.items():
        path = (submission / name).resolve()
        if (
            submission not in path.parents
            or hashlib.sha256(path.read_bytes()).hexdigest() != digest
        ):
            raise RuntimeError(f"invalid submission manifest: {name}")
    expected = {*manifest, "SHA256SUMS.json"}
    actual = {
        p.relative_to(submission).as_posix()
        for p in submission.rglob("*")
        if p.is_file()
    }
    if actual != expected or any(p.endswith((".key", ".pyc")) for p in actual):
        raise RuntimeError("submission has missing/unexpected or secret/cache files")
    current = datetime.now(timezone(timedelta(hours=7)))
    directory = (
        ROOT / "runs" / f"standalone-{current:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    )
    source = directory / "source"
    shutil.copytree(submission, source)
    venv = directory / "venv"
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    checks = {}

    def execute(name, command):
        print(f"Standalone: {name}", flush=True)
        result = subprocess.run(
            command, cwd=source, env=environment, capture_output=True, timeout=300
        )
        data = result.stdout + result.stderr
        (directory / f"{name}.log").write_bytes(data)
        if result.returncode:
            raise RuntimeError(
                f"standalone {name} failed: {data.decode('utf-8', errors='replace')[-2500:]}"
            )
        checks[name] = {
            "passed": True,
            "returncode": 0,
            "output_sha256": hashlib.sha256(data).hexdigest(),
        }
        return result.stdout.decode("utf-8", errors="replace"), data.decode(
            "utf-8", errors="replace"
        )

    execute("create-venv", [sys.executable, "-m", "venv", str(venv)])
    python = str(venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    execute("install", [python, "-m", "pip", "install", "-r", "requirements.txt"])
    _, tests = execute(
        "tests",
        [
            python,
            "-X",
            "utf8",
            "-E",
            "-B",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-v",
        ],
    )
    checks["tests"]["total"] = test_count(tests)
    for name, arguments in (
        ("default-demo", []),
        ("all-demo", ["demo", "--scenario", "all", "--quiet"]),
    ):
        stdout, _ = execute(
            name, [python, "-X", "utf8", "-E", "-B", "-m", "secure_rpc_lab", *arguments]
        )
        # Doc nghiem ngat output demo; loi Unicode khong duoc bi che boi replacement.
        demo_bytes = (directory / f"{name}.log").read_bytes()
        demo_bytes.decode("utf-8")
        if name == "all-demo":
            summary = json.loads(stdout)
        else:
            import re

            lines = len([line for line in stdout.splitlines() if line.strip()])
            if "\ufffd" in stdout or lines > 30:
                raise RuntimeError(
                    "standalone presentation must be UTF-8 and at most 30 nonempty lines"
                )
            checks[name].update(encoding="utf-8", nonempty_lines=lines)
            paths = re.findall(r"^\[LOG\] (.+)$", stdout, re.MULTILINE)
            if len(paths) != 1:
                raise RuntimeError("standalone demo summary missing")
            summary = json.loads(Path(paths[0].strip()).read_text(encoding="utf-8"))
        if not summary["passed"] or not summary["cleanup_verified"]:
            raise RuntimeError("standalone demo/cleanup failed")
        if len(summary["scenarios"]) != (3 if name == "default-demo" else 7):
            raise RuntimeError("standalone scenario coverage incomplete")
        checks[name]["cleanup_verified"] = True
    execute("pip-check", [python, "-m", "pip", "check"])
    if source_hashes(source) != source_hashes():
        raise RuntimeError("export source differs from working source")
    for name, digest in manifest.items():
        if hashlib.sha256((source / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"export file changed during verification: {name}")
    evidence = {
        "passed": True,
        "verified_at": current.isoformat(),
        "fresh_venv": True,
        "pythonpath_removed": True,
        "runtime_dependencies_only": True,
        "source_hashes": source_hashes(),
        "files": manifest,
        "checks": checks,
        "log_directory": directory.relative_to(ROOT).as_posix(),
    }
    target = ROOT / "docs/submission-verification.json"
    target.write_text(
        json.dumps(evidence, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        f"PASS: standalone {checks['tests']['total']} tests, default/all demos, dependencies; {target}"
    )


if __name__ == "__main__":
    main()
