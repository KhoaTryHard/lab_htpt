"""Kiểm chứng source hiện tại, output slide và contract; lưu bằng chứng thật."""

import ast
import hashlib
import importlib.metadata
import json
import platform
import re
import secrets
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from common import ROOT, configure_utf8, source_hashes, test_count, write_json


def main():
    configure_utf8()
    now = datetime.now(timezone(timedelta(hours=7)))
    directory = ROOT / "runs" / f"verify-{now:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    directory.mkdir(parents=True)
    before = source_hashes()
    python = [sys.executable, "-X", "utf8", "-E", "-B"]
    checks = {}

    def run(name, command):
        print(f"[VERIFY] {name}", flush=True)
        start = time.monotonic()
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=180)
        data = result.stdout + result.stderr
        (directory / f"{name}.log").write_bytes(data)
        if result.returncode:
            raise RuntimeError(
                f"{name} failed: {data.decode('utf-8', errors='replace')[-3500:]}"
            )
        checks[name] = {
            "passed": True,
            "seconds": round(time.monotonic() - start, 3),
            "output_sha256": hashlib.sha256(data).hexdigest(),
        }
        return data.decode("utf-8").replace("\r\n", "\n")

    tests = run("tests", [*python, "-m", "unittest", "discover", "-s", "tests", "-v"])
    checks["tests"]["total"] = test_count(tests)
    text = run("default_demo", [*python, "-m", "order_service_lab"])
    from order_service_lab.contract import validate_contract, yaml_text
    from order_service_lab.demo import SAMPLE_LINES

    if (
        "\ufffd" in text
        or len([line for line in text.splitlines() if line.strip()]) > 25
    ):
        raise RuntimeError("Presentation must be UTF-8 and at most 25 nonempty lines")
    positions = [text.index(line) for line in SAMPLE_LINES]
    if positions != sorted(positions):
        raise RuntimeError("Slide trace is out of order")
    summary_path = re.findall(r"^\[LOG\] (.+)$", text, re.MULTILINE)
    if len(summary_path) != 1:
        raise RuntimeError("Missing default summary")
    from pathlib import Path

    default_path = Path(summary_path[0].strip())
    if not default_path.is_absolute():
        default_path = ROOT / default_path
    default = json.loads(default_path.read_text(encoding="utf-8"))
    if (
        not default["passed"]
        or not default["cleanup_verified"]
        or default["forced_stop"]
    ):
        raise RuntimeError("Default demo/cleanup failed")
    checks["default_demo"].update(
        checks=default["checks"],
        cleanup_verified=True,
        nonempty_lines=len(text.splitlines()),
    )
    if "\n".join(SAMPLE_LINES) not in text or "File nộp: openapi.yaml" not in text:
        raise RuntimeError("Missing consecutive slide trace or exported YAML path")
    slide = json.loads(
        run(
            "slide39",
            [
                *python,
                "-m",
                "order_service_lab",
                "demo",
                "--scenario",
                "slide39",
                "--quiet",
                "--output-dir",
                str(directory / "slide39"),
            ],
        )
    )
    if not slide["passed"] or not slide["cleanup_verified"]:
        raise RuntimeError("Slide-only demo failed")
    validate_contract()
    if (ROOT / "openapi.yaml").read_text(encoding="utf-8") != yaml_text():
        raise RuntimeError("Exported YAML differs from authoritative contract")
    checks["openapi30"] = {"passed": True, "version": "3.0.3"}
    for name, command in (("lint", ["check"]), ("format", ["format", "--check"])):
        run(
            name,
            [
                *python,
                "-m",
                "ruff",
                *command,
                "--no-cache",
                "order_service_lab",
                "tests",
                "tools",
            ],
        )
    run("dependencies", [*python, "-m", "pip", "check"])
    for name in before:
        if name.endswith(".py"):
            ast.parse((ROOT / name).read_text(encoding="utf-8"), filename=name)
    checks["syntax"] = {"passed": True}
    if source_hashes() != before:
        raise RuntimeError("Source changed during verification")
    # Bằng chứng chia sẻ chỉ có response/trace; không sao chép runtime.json chứa khóa.
    default["output_dir"] = Path(default["output_dir"]).relative_to(ROOT).as_posix()
    default["openapi"]["file"] = (
        Path(default["openapi"]["file"]).relative_to(ROOT).as_posix()
    )
    public = text + json.dumps(default)
    if re.search(r"eyJ[\w-]+\.[\w-]+\.[\w-]+|BEGIN PRIVATE KEY|\"jwt_secret\"", public):
        raise RuntimeError("Credential in public evidence")
    write_json(ROOT / "docs/demo-evidence.json", default)
    (ROOT / "docs/demo-output.txt").write_text(text, encoding="utf-8", newline="\n")
    evidence = {
        "passed": True,
        "verified_at": now.isoformat(),
        "python": platform.python_version(),
        "dependencies": {
            name: importlib.metadata.version(name)
            for name in ["fastapi", "PyJWT", "uvicorn", "openapi-spec-validator"]
        },
        "checks": checks,
        "source_hashes": before,
        "log_directory": directory.relative_to(ROOT).as_posix(),
    }
    write_json(ROOT / "docs/verification.json", evidence)
    print(
        f"[ĐẠT] {checks['tests']['total']} tests; OpenAPI 3.0.3; trace slide39; {ROOT / 'docs/verification.json'}"
    )


if __name__ == "__main__":
    main()
