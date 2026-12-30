"""Chỉ chạy với ZIP do package.py tạo từ nguồn tin cậy."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

from package import LABS, MANIFEST, digest, verify

DEMOS = {
    4: (24, "leader_election", ["PASS: P4 stable"]),
    5: (
        40,
        "twopc demo",
        ["10/20/30", "coordinator-wait-crash", "vote-abort", "KET QUA KIEM CHUNG"],
    ),
    8: (40, "gossip_quorum_lab", ["DAT: 3/3", "TOMBSTONE"]),
    9: (45, "secure_rpc_lab", ["Balance=500", "BAD_MAC", "REPLAY", "ĐẠT 3/3"]),
    10: (
        26,
        "secure_group_lab",
        [
            "3 Encrypted Blocks",
            "6 Rekey Blocks",
            "ALLOW",
            "DENY",
            "đóng tiến trình/cổng TCP: ĐẠT",
        ],
    ),
    11: (
        36,
        "order_service_lab",
        ["201 Created", "409 Conflict", "404 Not Found", "401", "3.0.3", "ĐẠT"],
    ),
}


def check(root, n):
    lab = root / f"lab_lect{n}"
    env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
    }
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
        env.pop(key, None)

    def run(*cmd):
        result = subprocess.run(
            cmd,
            env=env,
            cwd=lab,
            capture_output=True,
            encoding="utf8",
            errors="replace",
            timeout=1000,
        )
        text = result.stdout + result.stderr
        if result.returncode:
            raise RuntimeError(f"{lab.name}: {cmd}\n{text[-3000:]}")
        return text

    python = [sys.executable, "-B", "-S"]
    if n >= 9:
        base = root.parent / f"venv{n}"
        run(sys.executable, "-m", "venv", str(base))
        python = [
            str(base / ("Scripts/python.exe" if os.name == "nt" else "bin/python")),
            "-B",
        ]
        run(*python, "-m", "pip", "install", "-r", "requirements.txt")
        run(*python, "-m", "pip", "check")
    count, command, markers = DEMOS[n]
    print(lab.name, "tests", flush=True)
    tests = run(*python, "-m", "unittest", "discover", "-s", "tests", "-v")
    if not re.search(rf"Ran {count} tests in .*?\s+OK\s*$", tests):
        raise ValueError(tests[-1000:])
    if n == 5:
        run(*python, "tools/check_evidence.py")
    print(lab.name, "demo", flush=True)
    trace = run(*python, "-m", *command.split())
    for marker in markers:
        if marker not in trace:
            raise ValueError(f"{marker} missing: {trace[-1000:]}")
    files = json.loads((lab / MANIFEST).read_bytes())
    if any(digest(lab / p) != sha for p, sha in files.items()):
        raise ValueError(lab)
    print(lab.name, "PASS", flush=True)
    return {
        "tests": count,
        "demo": command,
        "confirmed": markers,
        "fresh_venv": n >= 9,
        "verified_files": len(files),
    }


def check_archive(path):
    report = {
        "archive": path.name,
        "sha256": digest(path),
        "python": sys.version.split()[0],
    }
    with tempfile.TemporaryDirectory(prefix="g2-") as tmp:
        root = Path(tmp) / path.stem
        with ZipFile(path) as z:
            names = z.namelist()
            if len(set(names)) != len(names) or z.testzip():
                raise ValueError("ZIP")
            for name in names:
                rel = Path(name)
                if (
                    rel.is_absolute()
                    or rel.drive
                    or ".." in rel.parts
                    or rel.parts[0] != path.stem
                ):
                    raise ValueError(name)
            z.extractall(tmp)
        verify(root)
        hashes = {p: digest(p) for p in root.rglob("*") if p.is_file()}
        # Các lab đã được nghiệm thu tuần tự. Chạy tối đa hai bản độc lập khi thử ZIP.
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {n: pool.submit(check, root, n) for n in LABS}
            report["labs"] = {n: job.result() for n, job in jobs.items()}
        if (
            any(digest(p) != sha for p, sha in hashes.items())
            or digest(path) != report["sha256"]
        ):
            raise ValueError("Original files changed")
        report.update(
            files=len(hashes),
            manifest_before=True,
            unchanged_after=True,
            tests=sum(x["tests"] for x in report["labs"].values()),
            demos=len(LABS),
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = json.dumps(check_archive(args.archive), indent=2, ensure_ascii=False)
    if args.report:
        args.report.write_text(result + "\n", encoding="utf8")
    print(result)
