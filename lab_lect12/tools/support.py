"""Tiện ích hash dùng chung cho kiểm chứng và xuất bộ nộp."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes(root=ROOT):
    files = []
    for folder in ("dfs_lab", "tests", "tools"):
        files.extend(sorted((root / folder).glob("*.py")))
    files.extend(root / name for name in ("pyproject.toml", "requirements-report.txt", ".gitattributes"))
    return {path.relative_to(root).as_posix(): file_hash(path) for path in sorted(files)}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def require_verified():
    evidence = json.loads((ROOT / "docs/verification.json").read_text(encoding="utf-8"))
    if (not evidence["passed"] or evidence["test_count"] < 1
            or evidence["source_hashes"] != source_hashes()):
        raise RuntimeError("Source is not verified; run python tools/verify.py")
    return evidence
