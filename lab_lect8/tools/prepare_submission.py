"""Xuất thư mục source sạch để người nộp tự nén; kiểm tra hash trước/sau sao chép."""

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

from verify import source_hashes

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    evidence = json.loads((ROOT / "docs/verification.json").read_text(encoding="utf-8"))
    if evidence["source_hashes"] != source_hashes():
        raise RuntimeError("source differs from verified version; run tools/verify.py")
    files = [
        ROOT / name
        for name in (
            "README.md",
            "config.json",
            "pyproject.toml",
            ".gitignore",
            ".gitattributes",
            "requirements-report.txt",
            "docs/design-report.md",
            "docs/sample-traces.md",
            "docs/demo-output.txt",
            "docs/all-output.txt",
            "docs/verification.json",
            "output/pdf/lab8-design-report.pdf",
        )
    ]
    for folder in ("gossip_quorum_lab", "tests", "tools"):
        files.extend(sorted((ROOT / folder).glob("*.py")))
    if any(not path.is_file() for path in files):
        raise RuntimeError("missing submission files; build PDF and verify first")
    output = (
        args.output_dir
        or ROOT
        / "output/submission"
        / datetime.now().strftime("%Y%m%d-%H%M%S")
        / "lab_lect8"
    ).resolve()
    if output.exists():
        raise ValueError("submission output must be a new directory")
    if any(
        output == (ROOT / folder).resolve()
        or (ROOT / folder).resolve() in output.parents
        for folder in ("gossip_quorum_lab", "tests", "tools", "docs")
    ):
        raise ValueError("output must not be inside source directories")
    manifest = {}
    for path in files:
        relative = path.relative_to(ROOT)
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"copy checksum mismatch: {relative}")
        manifest[relative.as_posix()] = digest
    (output / "SHA256SUMS.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(
        f"{output} | {len(files)} files + SHA256SUMS.json | Tu nen thu muc nay de nop bai"
    )


if __name__ == "__main__":
    main()
