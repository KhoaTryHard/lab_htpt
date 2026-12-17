"""Duong dan, UTF-8 va hash dung chung cho cac cong cu ban giao."""

import hashlib
import re
import sys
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


def configure_utf8() -> None:
    sys.path.insert(0, str(ROOT))
    from secure_rpc_lab.presentation import configure_utf8 as configure

    configure()


def source_hashes(root: Path = ROOT) -> dict[str, str]:
    files = [root / name for name in FIXED_FILES]
    for folder in ("secure_rpc_lab", "tests", "tools"):
        files.extend(sorted((root / folder).glob("*.py")))
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in files
    }


def test_count(text: str) -> int:
    count = re.search(r"Ran (\d+) tests? in", text)
    if (
        not count
        or int(count[1]) == 0
        or "skipped=" in text
        or not text.rstrip().endswith("OK")
    ):
        raise RuntimeError("empty, skipped, or unsuccessful test suite")
    return int(count[1])
