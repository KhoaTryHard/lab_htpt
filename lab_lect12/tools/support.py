"""Tiện ích hash dùng chung cho kiểm chứng và xuất bộ nộp."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CERTIFICATE = "docs/submission-verification.json"
EVIDENCE_FILES = (
    "console.txt",
    "summary.json",
    "cluster/before-failure.json",
    "cluster/after-failure.json",
    *(
        f"cluster/trace/{role}.jsonl"
        for role in ("SERVER", "CLIENT_1", "CLIENT_2", "CLIENT_3")
    ),
)


def export_evidence(run: Path, root: Path = ROOT) -> None:
    """Chỉ lưu bằng chứng đọc được; kiểm tra đầu vào trước khi thay bản cũ."""
    for relative in EVIDENCE_FILES:
        if not (run / relative).is_file():
            raise FileNotFoundError(run / relative)
    root = root.resolve()
    target = root / "docs/evidence/demo"
    if (
        target.resolve() != target
        or not target.is_relative_to(root)
        or run.resolve().is_relative_to(target)
    ):
        raise ValueError("Invalid evidence destination")
    if target.exists():
        shutil.rmtree(target)
    for relative in EVIDENCE_FILES:
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(run / relative, destination)


def run_tests(root: Path = ROOT) -> tuple[int, str]:
    result = subprocess.run(
        [
            sys.executable,
            "-E",
            "-S",
            "-B",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-v",
        ],
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
    )
    transcript = result.stdout + result.stderr
    match = re.search(r"Ran (\d+) tests?", transcript)
    count = int(match[1]) if match else 0
    if result.returncode or not count:
        raise RuntimeError("Tests failed or no tests were discovered:\n" + transcript)
    return count, transcript


def verify_demo(directory: Path, root: Path = ROOT) -> dict:
    result = subprocess.run(
        [
            sys.executable,
            "-E",
            "-S",
            "-B",
            "-m",
            "dfs_lab",
            "demo",
            "--quiet",
            "--output-dir",
            str(directory),
        ],
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    summary = json.loads(result.stdout)
    if not summary["passed"] or not summary["cleanup_verified"]:
        raise RuntimeError("Demo or cleanup failed")
    return summary


def submission_files(root=ROOT):
    """Danh sách bàn giao; dữ liệu chunk/địa chỉ cũ không cần cho lần chạy mới."""
    names = (
        "README.md",
        "pyproject.toml",
        ".gitignore",
        ".gitattributes",
        "requirements-report.txt",
        "requirements-dev.txt",
        "VERIFY.md",
        "output/pdf/lab12-design-report.pdf",
        "docs/design-report.md",
        "docs/presentation.md",
        "docs/verification.json",
        "docs/evidence/test-output.txt",
    )
    files = [root / name for name in names]
    for folder in ("dfs_lab", "tests", "tools"):
        files.extend(sorted((root / folder).glob("*.py")))
    files.extend(root / "docs/evidence/demo" / relative for relative in EVIDENCE_FILES)
    return sorted(files)


def manifest_files(folder):
    """Bỏ qua đúng dữ liệu chạy demo/cache; vẫn phát hiện file source thêm hoặc mất."""
    result = set()
    for path in folder.rglob("*"):
        relative = path.relative_to(folder)
        if not path.is_file() or relative.as_posix() == "SHA256SUMS.json":
            continue
        if (
            relative.parts[0] == "runs"
            or any(
                part in {"__pycache__", ".ruff_cache", ".pytest_cache"}
                for part in relative.parts
            )
            or path.suffix in {".pyc", ".pyo"}
        ):
            continue
        result.add(relative.as_posix())
    return result


def check_manifest(folder):
    manifest = json.loads((folder / "SHA256SUMS.json").read_text(encoding="utf-8"))
    if manifest_files(folder) != set(manifest):
        raise RuntimeError("Submission file list does not match manifest")
    for name, expected in manifest.items():
        path = (folder / name).resolve()
        if not path.is_relative_to(folder.resolve()) or file_hash(path) != expected:
            raise RuntimeError(f"Submission checksum mismatch: {name}")
    return manifest


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes(root=ROOT):
    files = []
    for folder in ("dfs_lab", "tests", "tools"):
        files.extend(sorted((root / folder).glob("*.py")))
    files.extend(
        root / name
        for name in (
            "pyproject.toml",
            "requirements-report.txt",
            "requirements-dev.txt",
            ".gitattributes",
        )
    )
    return {
        path.relative_to(root).as_posix(): file_hash(path) for path in sorted(files)
    }


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def require_verified():
    evidence = json.loads((ROOT / "docs/verification.json").read_text(encoding="utf-8"))
    if (
        not evidence["passed"]
        or evidence["test_count"] < 1
        or evidence["source_hashes"] != source_hashes()
    ):
        raise RuntimeError("Source is not verified; run python tools/verify.py")
    return evidence
