"""Run one lab on a fresh CI runner. Labs 11 and 12 have dedicated workflows."""

import os
import re
import subprocess
import sys
from pathlib import Path

DEMOS = {
    1: (78, "-m latency_lab.demo --iterations 1 --output-dir reports/smoke"),
    2: (33, "run.py --rpc-demo"),
    3: (11, "-m logical_clock_simulator --mode demo --output-dir output-demo"),
    4: (24, "-m leader_election"),
    5: (40, "-m twopc demo"),
    6: (7, "-m replication_lab"),
    7: (60, "-m session_proxy_lab"),
    8: (40, "-m gossip_quorum_lab"),
    9: (45, "-m secure_rpc_lab"),
    10: (26, "-m secure_group_lab"),
}


def check(n):
    lab = Path(__file__).resolve().parents[1] / f"lab_lect{n}"
    count, demo = DEMOS[n]
    python = [sys.executable]

    def run(args, tests=0):
        result = subprocess.run(
            args,
            cwd=lab,
            env={**os.environ, **({"PYTHONPATH": "src"} if n == 2 else {})},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=900,
        )
        print(result.stdout, flush=True)
        result.check_returncode()
        if tests:
            match = re.search(
                r"(\d+) passed" if n == 1 else r"Ran (\d+) tests", result.stdout
            )
            if (
                not match
                or int(match[1]) < tests
                or (n != 1 and not result.stdout.rstrip().endswith("OK"))
                or re.search(r"\d+ skipped", result.stdout)
            ):
                raise RuntimeError("Incomplete test suite")

    if n == 1:
        run(["uv", "sync", "--frozen", "--python", sys.executable])
        python = ["uv", "run", "--frozen", "python"]
    elif n in (9, 10):
        run(python + ["-m", "pip", "install", "-r", "requirements-dev.txt"])
        run(python + ["-m", "pip", "check"])
    else:
        run(python + ["-m", "pip", "install", "ruff==0.15.14"])
    run(
        python
        + [
            "-m",
            "ruff",
            "check",
            "--select",
            "E9,F63,F7,F82",
            "--exclude",
            "output",
            "--no-cache",
            ".",
        ]
    )
    run(
        python
        + (
            ["-m", "pytest", "-q"]
            if n == 1
            else ["-m", "unittest", "discover", "-s", "tests", "-v"]
        ),
        count,
    )
    if n == 5:
        run(python + ["tools/check_evidence.py"])
    if n == 10:
        run(python + ["-m", "unittest", "discover", "-s", "tools/tests", "-v"], 8)
    run(python + demo.split())


if __name__ == "__main__":
    check(int(sys.argv[1]))
