"""Đường dẫn và hash dùng chung cho kiểm chứng, báo cáo và bộ nộp."""

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FIXED_FILES = (
    ".gitignore",
    ".gitattributes",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-report.txt",
    "README.md",
    "openapi.yaml",
    "docs/design-report.md",
    "docs/sample-traces.md",
)


def source_hashes(root=ROOT):
    files = [root / name for name in FIXED_FILES]
    for folder in ("order_service_lab", "tests", "tools"):
        files.extend(
            path
            for path in (root / folder).glob("*")
            if path.suffix in {".py", ".yaml"}
        )
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(files)
    }


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def test_count(text):
    match = re.search(r"Ran (\d+) tests? in", text)
    if (
        not match
        or int(match[1]) == 0
        or "skipped=" in text
        or not text.rstrip().endswith("OK")
    ):
        raise RuntimeError("Empty, skipped or unsuccessful test suite")
    return int(match[1])


def configure_utf8():
    from order_service_lab.server import configure_utf8 as configure

    configure()
