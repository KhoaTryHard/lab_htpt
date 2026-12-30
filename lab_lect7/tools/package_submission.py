"""Tạo ZIP bằng allowlist: không mang theo cache, log cũ hay PDF giáo trình."""

import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    files = [
        ROOT / name
        for name in (
            "README.md",
            "config.json",
            "pyproject.toml",
            ".gitignore",
            "requirements-report.txt",
        )
    ]
    for folder, pattern in (
        ("session_proxy_lab", "*.py"),
        ("tests", "*.py"),
        ("tools", "*.py"),
        ("docs", "*.md"),
        ("docs", "*.json"),
        ("docs", "*.txt"),
        ("output/pdf", "*.pdf"),
    ):
        files.extend(sorted((ROOT / folder).glob(pattern)))
    if (
        any(not path.is_file() for path in files)
        or not (ROOT / "output/pdf/lab7-design-report.pdf").is_file()
    ):
        raise RuntimeError("Missing submission files; build the PDF first")
    output = ROOT / "output/lab_lect7-submission.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        str(path.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in files
    }
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, f"lab_lect7/{path.relative_to(ROOT).as_posix()}")
        archive.writestr("lab_lect7/SHA256SUMS.json", json.dumps(manifest, indent=2))
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Corrupt ZIP")
    print(f"{output} | {len(files)} files + checksum manifest")


if __name__ == "__main__":
    main()
