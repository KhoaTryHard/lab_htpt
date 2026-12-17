"""Xuất bộ nộp độc lập có manifest SHA-256; không ghi đè thư mục đã tồn tại."""

import argparse
import shutil
from pathlib import Path

from support import ROOT, file_hash, require_verified, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output/submission/lab_lect12")
    args = parser.parse_args()
    require_verified()
    files = [ROOT / name for name in ("README.md", "pyproject.toml", ".gitignore", ".gitattributes",
                                      "requirements-report.txt", "output/pdf/lab12-design-report.pdf")]
    for folder in ("dfs_lab", "tests", "tools", "docs"):
        files.extend(path for path in (ROOT / folder).rglob("*") if path.is_file()
                     and "__pycache__" not in path.parts and path.suffix != ".pyc")
    if any(not path.is_file() for path in files):
        raise RuntimeError("Missing deliverable; verify source and build report first")
    output = args.output_dir.resolve()
    if output.exists():
        raise ValueError("Use a new output directory; existing submissions are preserved")
    protected = [ROOT / folder for folder in ("dfs_lab", "tests", "tools", "docs")]
    if any(output.is_relative_to(path.resolve()) for path in protected):
        raise ValueError("Output must be outside source/document directories")
    manifest = {}
    for path in sorted(set(files)):
        relative = path.relative_to(ROOT)
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        checksum = file_hash(path)
        if file_hash(target) != checksum:
            raise RuntimeError(f"Copy checksum mismatch: {relative}")
        manifest[relative.as_posix()] = checksum
    write_json(output / "SHA256SUMS.json", manifest)
    print(f"{output}\n{len(manifest)} files + SHA256SUMS.json")


if __name__ == "__main__":
    main()
