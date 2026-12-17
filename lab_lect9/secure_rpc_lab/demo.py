"""Demo mac dinh tren mot cum: slide40, sua goi, phat lai."""

import json
import secrets
from datetime import UTC, datetime
from pathlib import Path

from .harness import ROOT, Cluster
from .presentation import SCENARIO_TITLES
from .scenarios import DEFAULT_SCENARIOS, SCENARIOS


def run_demo(output=None, scenario=None, quiet=False):
    output = (
        Path(output)
        if output
        else ROOT / "runs" / f"{datetime.now(UTC):%Y%m%d-%H%M%S}-{secrets.token_hex(4)}"
    )
    output = output.resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError("demo output directory must be new or empty")
    output.mkdir(parents=True, exist_ok=True)
    emit = (lambda line: None) if quiet else (lambda line: print(line, flush=True))
    selected = (
        list(SCENARIOS)
        if scenario == "all"
        else [scenario]
        if scenario
        else list(DEFAULT_SCENARIOS)
    )
    summary = {
        "passed": False,
        "cluster_count": 1,
        "scenarios": [],
        "cleanup_verified": False,
    }
    cluster = None
    try:
        cluster = Cluster(output / "cluster")
        with cluster:
            summary["startup"] = cluster.startup
            pids = cluster.startup["process_ids"]
            emit(
                f"[LAB09] 3 tiến trình TCP | Alice={pids['Alice']} | KDC={pids['KDC']} | Bob={pids['Bob']}"
            )
            emit("[INFO] Nonce hiển thị rút gọn; giá trị đầy đủ có trong trace.")
            for index, name in enumerate(selected, 1):
                emit(f"\n[PHẦN {index}] {SCENARIO_TITLES[name]}")
                result = {"scenario": name, "passed": False}
                summary["scenarios"].append(result)
                result["evidence"] = SCENARIOS[name](cluster, emit)
                result["passed"] = True
        summary["passed"] = True
        return summary
    except BaseException as exc:
        summary["error"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        summary["cleanup_verified"] = bool(cluster and cluster.cleanup_verified)
        summary["passed"] = summary["passed"] and summary["cleanup_verified"]
        path = output / "summary.json"
        path.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        passed = sum(item["passed"] for item in summary["scenarios"])
        cleanup = (
            "KDC/Bob đã dừng, cổng TCP đã đóng."
            if summary["cleanup_verified"]
            else "Tiến trình/cổng chưa đóng hết."
        )
        emit(
            f"\n[RESULT] {'ĐẠT' if summary['passed'] else 'CHƯA ĐẠT'} {passed}/{len(selected)} phần | {cleanup}"
        )
        emit(f"[LOG] {path}")
