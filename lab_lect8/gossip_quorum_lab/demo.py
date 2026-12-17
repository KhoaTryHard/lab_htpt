"""Điều phối demo: chọn kịch bản, tạo thư mục chạy và lưu summary một lần."""

import json
import uuid
from datetime import datetime
from pathlib import Path

from .harness import PROJECT_ROOT, Cluster
from .presentation import console, present_scenario, run_presentation
from .scenarios import OPTIONS, SCENARIOS, TITLES, Emitter, silent, slide38


def run_scenarios(names: list[str], directory: Path, emit: Emitter) -> dict:
    results = []
    for index, name in enumerate(names, 1):
        emit(f"\n=== {index}. {TITLES[name]} ===")
        cluster = Cluster(directory / name, **OPTIONS.get(name, {}))
        try:
            with cluster:
                evidence = (
                    slide38(cluster, emit)
                    if name == "slide38"
                    else SCENARIOS[name](cluster)
                )
            result = {"scenario": name, "passed": True, "evidence": evidence}
            if name != "slide38":
                present_scenario(name, evidence, emit)
        except (AssertionError, ValueError, OSError, RuntimeError) as exc:
            result = {"scenario": name, "passed": False, "error": str(exc)}
        result["cleanup_verified"] = cluster.cleanup_verified
        result["passed"] = result["passed"] and cluster.cleanup_verified
        results.append(result)
        emit(
            f"[{'PASS' if result['passed'] else 'FAIL'}] {name}; cleanup={cluster.cleanup_verified}"
        )
        if not result["passed"]:
            emit(f"[ERROR] {result.get('error', 'Cluster cleanup failed')}")
            break
    emit(f"\nKet qua: {sum(r['passed'] for r in results)}/{len(names)} PASS")
    return {
        "passed": len(results) == len(names) and all(r["passed"] for r in results),
        "scenarios": results,
        "output": str(directory),
        "cluster_count": len(results),
        "cleanup_verified": all(r["cleanup_verified"] for r in results),
    }


def run_demo(
    scenario: str = "lab", output: Path | None = None, quiet: bool = False
) -> dict:
    if scenario not in ("lab", "all", *SCENARIOS):
        raise ValueError(f"unknown scenario: {scenario}")
    directory = (
        Path(output).resolve()
        if output
        else PROJECT_ROOT
        / "runs"
        / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    )
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("output directory must be new or empty")
    directory.mkdir(parents=True, exist_ok=True)
    emit = silent if quiet else console
    summary = (
        run_presentation(directory, emit)
        if scenario == "lab"
        else run_scenarios(
            list(SCENARIOS) if scenario == "all" else [scenario], directory, emit
        )
    )
    path = directory / "summary.json"
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    emit(f"[LOG] {path}")
    return summary
