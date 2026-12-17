"""Demo mac dinh tren mot cum: slide40, sua goi, phat lai."""

import json
import secrets
from datetime import UTC, datetime
from pathlib import Path

from .harness import ROOT, Cluster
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
            emit("[LAB09] KDC + Client Alice + Server Bob | 3 tien trinh TCP that")
            for name in selected:
                emit(f"\n[DEMO] {name}")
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
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        emit(
            f"\n[RESULT] {'DAT' if summary['passed'] else 'CHUA DAT'} | cleanup={summary['cleanup_verified']}"
        )
        emit(f"[LOG] {path}")
