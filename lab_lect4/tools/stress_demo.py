# Lap lai kich ban mac dinh de kiem tra do on dinh cua viec bau lai leader.
# Dung select_addresses va run_demo tu runner.py, dung Trace tu trace.py.
# Luu log tung lan va summary.json de tools/build_report.py tong hop.
# Duoc chay rieng tu dong lenh, mac dinh lap hai muoi lan.

"""Run the default scenario repeatedly and preserve every real trace."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from leader_election.runner import select_addresses, run_demo
from leader_election.trace import Trace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--base-port", type=int, default=None)
    parser.add_argument("--output", default="logs/stress")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("runs must be positive")
    try:
        addresses = select_addresses(args.base_port)
    except ValueError as exc:
        parser.error(str(exc))
    output = Path(args.output)
    results = []
    for index in range(1, args.runs + 1):
        trace = Trace(output / f"run-{index:02d}", console=False)
        try:
            result = run_demo(addresses, trace)
            results.append({"run": index, **result.__dict__})
            print(
                f"Run {index:02d}/{args.runs}: {'PASS' if result.passed else 'FAIL'} "
                f"failover={result.failover_seconds:.3f}s rounds={result.completed_rounds}",
                flush=True,
            )
        finally:
            trace.close()
    summary = {
        "runs": args.runs,
        "passed": sum(r["passed"] for r in results),
        "results": results,
    }
    (output / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(f"Summary: {summary['passed']}/{args.runs} PASS", flush=True)
    return 0 if summary["passed"] == args.runs else 1


if __name__ == "__main__":
    sys.exit(main())
