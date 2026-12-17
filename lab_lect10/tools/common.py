"""Hash source và tiện ích xuất bằng chứng, dùng được trong bộ nộp độc lập."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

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
    "docs/submission-readme.md",
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_hashes(root=ROOT):
    files = [root / name for name in FIXED_FILES]
    for folder in ("secure_group_lab", "tests", "tools"):
        files.extend(sorted((root / folder).glob("*.py")))
    return {p.relative_to(root).as_posix(): digest(p) for p in files}


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def configure_utf8():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def run(command, cwd=ROOT, timeout=120):
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment["PYTHONUTF8"] = "1"
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        errors="strict",
        timeout=timeout,
        env=environment,
    )
    output = result.stdout + result.stderr
    if result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}): {command}\n{output}")
    return output


def test_count(output):
    match = re.search(r"Ran (\d+) tests? in", output)
    if (
        not match
        or int(match[1]) == 0
        or not output.rstrip().endswith("OK")
        or "skipped=" in output
    ):
        raise RuntimeError("Empty, skipped or unsuccessful test suite")
    if "ResourceWarning" in output or "Traceback" in output:
        raise RuntimeError("Warnings/traceback in test output")
    return int(match[1])


def verified_inputs():
    evidence = read_json(ROOT / "docs/verification.json")
    hashes = source_hashes()
    if evidence.get("passed") is not True or evidence.get("source_hashes") != hashes:
        raise RuntimeError("Source changed: run tools/verify.py")
    for name, value in evidence["evidence_hashes"].items():
        if digest(ROOT / name) != value:
            raise RuntimeError(f"Evidence changed: {name}")
    return evidence, hashes
