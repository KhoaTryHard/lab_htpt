"""Xuất sáu thư mục đã kiểm chứng. Tạo ZIP mới, giữ nguyên mọi bản cũ."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
LABS = (1, 2, 3, 6, 7, 12)
MANIFEST = "SHA256SUMS.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(folder):
    return {
        p.relative_to(folder).as_posix(): digest(p)
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p != folder / MANIFEST
    }


def verify(folder):
    for number in LABS:
        lab = folder / f"lab_lect{number}"
        expected = json.loads((lab / MANIFEST).read_text(encoding="utf8"))
        if not expected or inventory(lab) != expected:
            raise ValueError(f"Manifest mismatch: {lab}")
        print(lab.name, len(expected), "verified files")


def export(target, dfs):
    # Dùng danh sách tệp Git để không mang cache, dữ liệu cũ hoặc tài liệu cá nhân.
    target.mkdir(parents=True, exist_ok=False)
    for name in ("README.md", "RUBRIC_CHECKLIST.md"):
        shutil.copyfile(ROOT / "group1" / name, target / name)
    for number in LABS:
        folder = target / f"lab_lect{number}"
        if number == 12:
            shutil.copytree(dfs, folder)
            continue
        names = (
            subprocess.check_output(
                ["git", "ls-files", "-z", "--", folder.name], cwd=ROOT
            )
            .decode()
            .split("\0")
        )
        folder.mkdir()
        for name in filter(None, names):
            rel = Path(name).relative_to(folder.name)
            if rel.suffix.lower() == ".pdf" and rel.parts[:2] != ("output", "pdf"):
                continue
            if rel.parts[0] in {".github", "runs"} or rel.name == ".gitignore":
                continue
            dst = folder / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dst)
        (folder / MANIFEST).write_text(
            json.dumps(inventory(folder), indent=2) + "\n", encoding="utf8"
        )
    verify(target)
    archive = target.with_suffix(".zip")
    with ZipFile(archive, "x", ZIP_DEFLATED) as z:
        for path in sorted(target.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(target.parent).as_posix())
    with ZipFile(archive) as z:
        if z.testzip():
            raise RuntimeError("Corrupt archive")
    print(archive, digest(archive))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dfs", type=Path, help="Verified Lab 12 export")
    parser.add_argument("--parent", type=Path, default=ROOT.parent / "submissions")
    opts = parser.parse_args()
    stamp = datetime.now(timezone(timedelta(hours=7))).strftime("%Y%m%d-%H%M%S")
    target = opts.parent / f"Group1-Attendance-Labs-{stamp}"
    if opts.dfs:
        export(target, opts.dfs)
    else:
        with tempfile.TemporaryDirectory() as staging:
            dfs = Path(staging) / "lab_lect12"
            tools = ROOT / "lab_lect12/tools"
            subprocess.run(
                [sys.executable, tools / "prepare_submission.py", "--output-dir", dfs],
                check=True,
            )
            subprocess.run(
                [sys.executable, tools / "verify_submission.py", "--submission", dfs],
                check=True,
            )
            export(target, dfs)
