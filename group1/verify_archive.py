"""Kiểm thử bản ZIP vừa xuất trong thư mục tạm, độc lập với repo."""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from package import LABS, digest, verify


def run(folder, command, expected, env):
    result = subprocess.run(
        command,
        cwd=folder,
        env=env,
        capture_output=True,
        encoding="utf8",
        errors="replace",
        timeout=480,
    )
    output = result.stdout + result.stderr
    if result.returncode or not re.search(expected, output):
        raise RuntimeError(f"{folder.name}: {command}\n{output[-3000:]}")
    print(folder.name, "PASS", *command[1:], flush=True)
    return output


def check_archive(path, output):
    report = {
        "archive": path.name,
        "sha256": digest(path),
        "python": sys.version.split()[0],
        "labs": {},
    }
    with tempfile.TemporaryDirectory(prefix="htpt-") as temp:
        root = Path(temp) / path.stem
        with ZipFile(path) as z:
            for name in z.namelist():
                rel = Path(name)
                if (
                    rel.is_absolute()
                    or rel.drive
                    or ".." in rel.parts
                    or rel.parts[0] != path.stem
                    or set(rel.parts)
                    & {".venv", "__pycache__", "runs", ".git", "node_modules"}
                ):
                    raise ValueError(name)
            z.extractall(temp)
        verify(root)
        originals = {p: digest(p) for p in root.rglob("*") if p.is_file()}
        env = {
            **os.environ,
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "UV_LINK_MODE": "copy",
        }
        for key in ("PYTHONPATH", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT"):
            env.pop(key, None)
        python = [sys.executable, "-B"]
        demos = {
            1: (
                [
                    "uv",
                    "run",
                    "--frozen",
                    "python",
                    "-m",
                    "latency_lab.demo",
                    "--iterations",
                    "1",
                    "--output-dir",
                    "reports/check",
                ],
                "PASS: 24",
            ),
            2: (python + ["run.py", "--rpc-demo"], "KẾT QUẢ RPC: PASS"),
            3: (
                python
                + [
                    "-m",
                    "logical_clock_simulator",
                    "--mode",
                    "demo",
                    "--output-dir",
                    "output-demo",
                ],
                r"Lamport: 5 .*Vector: \[2, 2, 2\]",
            ),
            6: (python + ["-m", "replication_lab"], "PASS 7/7"),
            7: (python + ["-m", "session_proxy_lab"], "Da dong cac tien trinh"),
            12: (python + ["-m", "dfs_lab"], "Recovered 7/7 chunks"),
        }
        for n in LABS:
            lab = root / f"lab_lect{n}"
            count = {1: 78, 2: 33, 3: 11, 6: 7, 7: 60, 12: 35}[n]
            if n == 1:
                run(
                    lab,
                    ["uv", "sync", "--frozen", "--python", sys.executable],
                    ".*",
                    env,
                )
                test = ["uv", "run", "--frozen", "pytest", "-q", "--tb=short"]
                pattern = rf"{count} passed"
            else:
                test = python + ["-m", "unittest", "discover", "-s", "tests", "-q"]
                pattern = rf"Ran {count} tests[\s\S]*\bOK\b"
            test_env = {**env, "PYTHONPATH": "src"} if n == 2 else env
            run(lab, test, pattern, test_env)
            cmd, expected = demos[n]
            run(lab, cmd, expected, env)
            manifest = json.loads((lab / "SHA256SUMS.json").read_text(encoding="utf8"))
            if any(digest(lab / k) != v for k, v in manifest.items()):
                raise RuntimeError(f"Original file changed: {lab.name}")
            report["labs"][lab.name] = {
                "tests_passed": count,
                "demo_passed": True,
                "verified_files": len(manifest),
            }
        if digest(path) != report["sha256"] or any(
            digest(p) != sha for p, sha in originals.items()
        ):
            raise RuntimeError(
                "Archive or original content changed during verification"
            )
        report.update(files=len(originals), manifest_before=True, unchanged_after=True)
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(
        "PASS",
        sum(x["tests_passed"] for x in report["labs"].values()),
        "tests, 6 demos",
    )


if __name__ == "__main__":
    check_archive(Path(sys.argv[1]), Path(sys.argv[2]))
