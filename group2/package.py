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
LABS = (4, 5, 8, 9, 10, 11)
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


def rebuild_exports(staging):
    """Use each lab's verifier-bound allowlist, including Lab 10's certificate."""
    for number in (8, 9, 10, 11):
        lab = ROOT / f"lab_lect{number}"
        command = (
            [sys.executable]
            if number == 8
            else [
                "uv",
                "run",
                "--no-project",
                "--isolated",
                "--python",
                sys.executable,
                "--with-requirements",
                "requirements.txt",
                "python",
            ]
        )
        command.extend(
            ["tools/prepare_submission.py", "--output-dir", str(staging / lab.name)]
        )
        if number == 10:
            command.append("--require-verified")
        subprocess.run(command, cwd=lab, check=True)


def export(target, exports):
    # Dùng danh sách tệp Git để không mang cache, dữ liệu cũ hoặc tài liệu cá nhân.
    target.mkdir(parents=True, exist_ok=False)
    for name in ("README.md", "RUBRIC_CHECKLIST.md"):
        shutil.copyfile(ROOT / "group2" / name, target / name)
    for number in LABS:
        folder = target / f"lab_lect{number}"
        if number >= 8:
            source = exports / folder.name
            for path in source.rglob("*.py"):
                current = ROOT / folder.name / path.relative_to(source)
                if not current.is_file() or digest(path) != digest(current):
                    raise ValueError(f"Stale export: {path}")
            shutil.copytree(source, folder)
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
            if rel.suffix.lower() == ".pdf" and rel.name not in {
                "bao_cao_kien_truc_ring.pdf",
                "lab5-design-report.pdf",
            }:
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
    for p in target.rglob("*"):
        if p.name in {
            "runs",
            ".venv",
            ".env",
            "runtime.json",
            "__pycache__",
            "secrets",
            "node_modules",
            ".git",
            "tmp",
            ".ruff_cache",
        } or p.suffix.lower() in {".key", ".pem", ".db", ".zip", ".pyc", ".pptx"}:
            raise ValueError(p)
        if p.suffix in {".txt", ".log", ".json", ".jsonl", ".md", ".yaml", ".py"}:
            import re

            if re.search(
                rb"eyJ[\w-]+\.[\w-]+\.[\w-]+|-----BEGIN [A-Z ]*PRIVATE KEY-----",
                p.read_bytes(),
            ):
                raise ValueError(p)
    for n in LABS:
        lab = target / f"lab_lect{n}"
        if len(list(lab.rglob("*.pdf"))) != 1 or not (lab / "README.md").exists():
            raise ValueError(lab)
    if len(list((target / "lab_lect5/evidence").rglob("wal.jsonl"))) != 12:
        raise ValueError("Missing WAL")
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
    parser.add_argument(
        "--exports",
        type=Path,
        help="Parent of verified lab_lect8 through lab_lect11 exports",
    )
    parser.add_argument("--parent", type=Path, default=ROOT.parent / "submissions")
    opts = parser.parse_args()
    stamp = datetime.now(timezone(timedelta(hours=7))).strftime("%Y%m%d-%H%M%S")
    target = opts.parent / f"Group2-Midterm-Exam-Labs-{stamp}"
    if opts.exports:
        export(target, opts.exports)
    else:
        with tempfile.TemporaryDirectory() as temp:
            staging = Path(temp)
            rebuild_exports(staging)
            export(target, staging)
