"""Hash source, kiểm tra bộ nộp và tiện ích bằng chứng dành cho workspace."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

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
        files.extend(sorted((root / folder).rglob("*.py")))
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


def validate_manifest(directory):
    """Bộ nộp phải khớp chính xác manifest; không chấp nhận tệp thừa hoặc link."""
    root = Path(directory).resolve(strict=True)
    manifest = read_json(root / "SHA256SUMS.json")
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError("Manifest must be a nonempty object")
    for name, expected in manifest.items():
        relative = PurePosixPath(name)
        if (
            not name
            or relative.is_absolute()
            or relative.as_posix() != name
            or ".." in relative.parts
            or "\\" in name
            or ":" in name
            or name == "SHA256SUMS.json"
        ):
            raise ValueError(f"Invalid manifest path: {name}")
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError(f"Invalid digest: {name}")
        target = root / name
        if not target.resolve().is_relative_to(root):
            raise ValueError(f"Invalid manifest path: {name}")
    actual = set()
    for path in root.rglob("*"):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f"Links are not allowed in submission: {path}")
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
    expected_files = set(manifest) | {"SHA256SUMS.json"}
    if missing := expected_files - actual:
        raise ValueError(f"Missing files: {sorted(missing)}")
    if extra := actual - expected_files:
        raise ValueError(f"Unexpected files: {sorted(extra)}")
    for name, expected in manifest.items():
        if digest(root / name) != expected:
            raise ValueError(f"Hash mismatch: {name}")
    return manifest


def replace_evidence(staged, workspace=ROOT):
    """Chỉ thay thư mục bằng chứng sinh ra; loại mọi log cũ sau khi kiểm chứng đạt."""
    workspace = Path(workspace).resolve(strict=True)
    source = Path(staged).resolve(strict=True)
    temporary = workspace / "tmp"
    target = workspace / "docs/evidence"
    if source == temporary or not source.is_relative_to(temporary):
        raise ValueError("Staged evidence must be inside workspace tmp/")
    if target.is_symlink() or not target.resolve().is_relative_to(workspace):
        raise ValueError("Evidence target must stay inside workspace")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.rmtree(target)
    source.replace(target)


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
