"""Kiem tra cach tinh phan vi va dinh dang bao cao."""

import csv
import json

from latency_lab.reporting import (
    CSV_FIELDS,
    percentile,
    render_analysis,
    write_reports,
)
from latency_lab.scenarios import MODES, RTTS, SCENARIOS


def test_nearest_rank_matches_original_even_sample_size() -> None:
    assert percentile([10, 20], 50) == 10
    assert percentile([10, 20], 95) == 20
    assert percentile([7], 50) == 7


def test_report_contracts(tmp_path) -> None:
    rows = []
    for rtt in RTTS:
        for scenario in SCENARIOS:
            for mode in MODES:
                local_error = scenario == "invalid_format" and mode == "client"
                rows.append(
                    {
                        "rtt": rtt,
                        "scenario": scenario,
                        "mode": mode,
                        "iteration": 1,
                        "feedback_ms": 0.1 if local_error else rtt + 10,
                        "http_request_count": 0 if local_error else 1,
                        "request_body_bytes": 0 if local_error else 100,
                        "response_body_bytes": 0 if local_error else 80,
                        "outcome": "client-validation-error"
                        if local_error
                        else ("success" if scenario == "valid" else "server-error"),
                        "http_status": None
                        if local_error
                        else (
                            201 if scenario == "valid" else 409 if scenario == "duplicate" else 422
                        ),
                        "code": None,
                    }
                )
    summary = write_reports(rows, tmp_path, iterations=1)
    with (tmp_path / "benchmark.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == list(CSV_FIELDS)
        assert len(list(reader)) == 24
    assert summary == json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert len(summary) == 24
    assert summary[0]["median_feedback_ms"] == 10
    assert summary[1]["requests"] == 0
    assert summary[1]["http_statuses"] == "local"
    assert summary[0]["http_statuses"] == "422"
    assert not (tmp_path / "report.html").exists()
    analysis = (tmp_path / "analysis.md").read_text(encoding="utf-8")
    assert "Latency is zero" in analysis
    assert "Task 1" in analysis and "Task 2" in analysis and "Task 3" in analysis
    assert "Node.js" in analysis
    assert "trình duyệt" in analysis
    assert "**1 mẫu**" in analysis
    assert "P95 nearest-rank chính là mẫu lớn nhất" in analysis
    assert "latency_lab.web" in analysis
    assert analysis.count("| PASS") == 24


def test_ab_comparison_uses_mode_instead_of_group_order() -> None:
    summary = [
        {
            "rtt": rtt,
            "scenario": "invalid_format",
            "mode": mode,
            "n": 30,
            "median_feedback_ms": 0.125 if mode == "client" else rtt + 10.125,
            "p95_feedback_ms": 0.125 if mode == "client" else rtt + 10.125,
            "requests": 0 if mode == "client" else 30,
            "http_statuses": "local" if mode == "client" else "422",
        }
        for rtt in RTTS
        for mode in ("client", "server")
    ]

    analysis = render_analysis(summary, total=240, iterations=30)

    for rtt in RTTS:
        assert f"| {rtt} | {rtt + 10.125:.3f} | 0.125 | {rtt + 10:.3f} | 30 / 0 |" in analysis
