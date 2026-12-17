"""Đóng gói theo allowlist, kiểm tra source đã được verify và checksum ZIP."""

import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from verify import source_hashes

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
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
            "requirements-report.txt",
            "docs/design-report.md",
            "docs/sample-traces.md",
            "docs/verification.json",
            "output/pdf/lab8-design-report.pdf",
        )
    ]
    for folder in ("gossip_quorum_lab", "tests", "tools"):
        files.extend(sorted((ROOT / folder).glob("*.py")))
    if (
        any(not p.is_file() for p in files)
        or not (ROOT / "gossip_quorum_lab/__main__.py").is_file()
    ):
        raise RuntimeError(
            "missing submission files; build the report and verify first"
        )
    manifest = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in files
    }
    output = ROOT / "output/lab_lect8-submission.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, f"lab_lect8/{path.relative_to(ROOT).as_posix()}")
        archive.writestr("lab_lect8/SHA256SUMS.json", json.dumps(manifest, indent=2))
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("corrupt ZIP")
        for name, digest in manifest.items():
            if hashlib.sha256(archive.read(f"lab_lect8/{name}")).hexdigest() != digest:
                raise RuntimeError(f"checksum mismatch: {name}")
    print(f"{output} | {len(files)} files + SHA256SUMS.json")


if __name__ == "__main__":
    main()
