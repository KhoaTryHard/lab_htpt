"""Cài và chạy bản nộp trong bản sao cùng venv mới; kiểm tra wheel chứa YAML."""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

from common import ROOT, configure_utf8, source_hashes, test_count, write_json


def main():
    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", type=Path, required=True)
    args = parser.parse_args()
    submission = args.submission.resolve()
    manifest = json.loads((submission / "SHA256SUMS.json").read_text(encoding="utf-8"))
    for name, digest in manifest.items():
        path = (submission / name).resolve()
        if (
            submission not in path.parents
            or hashlib.sha256(path.read_bytes()).hexdigest() != digest
        ):
            raise RuntimeError(f"Invalid manifest entry: {name}")
    actual = {
        path.relative_to(submission).as_posix()
        for path in submission.rglob("*")
        if path.is_file()
    }
    if actual != {*manifest, "SHA256SUMS.json"} or any(
        name.endswith((".key", ".pyc")) for name in actual
    ):
        raise RuntimeError("Unexpected/missing/secret files in submission")
    directory = ROOT / "runs" / f"standalone-{secrets.token_hex(6)}"
    source = directory / "source"
    shutil.copytree(submission, source)
    venv = directory / "venv"
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    checks = {}

    def run(name, command, *, cwd=source):
        print(f"[STANDALONE] {name}", flush=True)
        result = subprocess.run(
            command, cwd=cwd, env=environment, capture_output=True, timeout=240
        )
        data = result.stdout + result.stderr
        (directory / f"{name}.log").write_bytes(data)
        if result.returncode:
            raise RuntimeError(
                f"{name}: {data.decode('utf-8', errors='replace')[-3000:]}"
            )
        checks[name] = {
            "passed": True,
            "output_sha256": hashlib.sha256(data).hexdigest(),
        }
        return result.stdout.decode("utf-8"), data.decode("utf-8")

    run("create_venv", [sys.executable, "-m", "venv", str(venv)])
    python = str(venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    run("install_runtime", [python, "-m", "pip", "install", "-r", "requirements.txt"])
    _, tests = run(
        "tests",
        [
            python,
            "-X",
            "utf8",
            "-E",
            "-B",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-v",
        ],
    )
    checks["tests"]["total"] = test_count(tests)
    default, _ = run(
        "default_demo", [python, "-X", "utf8", "-E", "-B", "-m", "order_service_lab"]
    )
    from order_service_lab.demo import SAMPLE_LINES

    if "[KẾT QUẢ] ĐẠT" not in default or any(
        line not in default for line in SAMPLE_LINES
    ):
        raise RuntimeError("Standalone default output differs from slide")
    if (
        "\n".join(SAMPLE_LINES) not in default.replace("\r\n", "\n")
        or len(default.splitlines()) > 25
    ):
        raise RuntimeError(
            "Standalone output must keep consecutive sample lines and fit 25 lines"
        )
    paths = re.findall(r"^\[LOG\] (.+)$", default, re.MULTILINE)
    if len(paths) != 1:
        raise RuntimeError("Missing standalone evidence path")
    default_path = Path(paths[0].strip())
    if not default_path.is_absolute():
        default_path = source / default_path
    default_summary = json.loads(default_path.read_text(encoding="utf-8"))
    if not default_summary["passed"] or not default_summary["cleanup_verified"]:
        raise RuntimeError("Standalone default demo or cleanup failed")
    checks["default_demo"].update(
        nonempty_lines=len(default.splitlines()),
        cleanup_verified=True,
        relative_log_path=not Path(paths[0].strip()).is_absolute(),
    )
    slide_text, _ = run(
        "slide39",
        [
            python,
            "-X",
            "utf8",
            "-E",
            "-B",
            "-m",
            "order_service_lab",
            "demo",
            "--scenario",
            "slide39",
            "--quiet",
        ],
    )
    slide = json.loads(slide_text)
    if not slide["passed"] or not slide["cleanup_verified"]:
        raise RuntimeError("Standalone slide39 demo failed")
    run("dependencies", [python, "-m", "pip", "check"])
    run("install_package", [python, "-m", "pip", "install", "--no-deps", "."])
    installed, _ = run(
        "installed_package_demo",
        [
            python,
            "-I",
            "-m",
            "order_service_lab",
            "demo",
            "--scenario",
            "slide39",
            "--quiet",
            "--output-dir",
            str(directory / "installed-demo"),
        ],
        cwd=directory,
    )
    if not json.loads(installed)["passed"]:
        raise RuntimeError("Installed package demo failed")
    if source_hashes(source) != source_hashes():
        raise RuntimeError("Export differs from current source")
    for name, digest in manifest.items():
        if hashlib.sha256((source / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Export changed during verification: {name}")
    write_json(
        ROOT / "docs/submission-verification.json",
        {
            "passed": True,
            "fresh_venv": True,
            "runtime_dependencies_only": True,
            "installed_package_verified": True,
            "source_hashes": source_hashes(),
            "files": manifest,
            "checks": checks,
            "log_directory": directory.relative_to(ROOT).as_posix(),
        },
    )
    print("[ĐẠT] Bộ nộp độc lập, venv mới và package đã cài.")


if __name__ == "__main__":
    main()
