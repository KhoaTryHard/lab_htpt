"""Chay demo A/B de do tac dong cua validation tai client den do tre phan hoi."""

import argparse
import logging
import math
import signal
import sys
from itertools import product
from pathlib import Path
from types import FrameType
from typing import Any

import httpx

from latency_lab import ROOT
from latency_lab.client import NodeClient, find_node
from latency_lab.processes import LabServices
from latency_lab.reporting import (
    FALLACIES,
    MEASUREMENT_FIELDS,
    percentile,
    render_table,
    write_reports,
)
from latency_lab.scenarios import MODES, RTTS, SCENARIOS


def interrupted(_signum: int, _frame: FrameType | None) -> None:
    raise KeyboardInterrupt


def check_result(result: dict[str, Any], scenario: str, mode: str) -> None:
    local = scenario == "invalid_format" and mode == "client"
    expected = SCENARIOS[scenario]
    expected_result = (
        ("client-validation-error", None, "LOCAL_VALIDATION_ERROR", 0)
        if local
        else (expected.outcome, expected.http_status, expected.code, 1)
    )
    actual = tuple(
        result.get(field) for field in ("outcome", "http_status", "code", "http_request_count")
    )
    if actual != expected_result:
        raise RuntimeError(f"Unexpected result for {scenario}/{mode}: {result}")
    feedback = result.get("feedback_ms")
    if not isinstance(feedback, (int, float)) or not math.isfinite(feedback) or feedback < 0:
        raise RuntimeError(f"Invalid feedback measurement: {feedback}")
    for field in ("request_body_bytes", "response_body_bytes"):
        value = result.get(field)
        if not isinstance(value, int) or (value != 0 if local else value <= 0):
            raise RuntimeError(f"Invalid {field}: {value}")


def measure(
    iterations: int, *, server_port: int = 3001, proxy_port: int = 3000
) -> list[dict[str, Any]]:
    if iterations < 1:
        raise ValueError("iterations must be a positive integer")
    node = find_node()
    rows: list[dict[str, Any]] = []
    total = len(RTTS) * len(SCENARIOS) * len(MODES) * iterations
    with (
        LabServices(server_port=server_port, proxy_port=proxy_port) as services,
        NodeClient(
            f"http://127.0.0.1:{proxy_port}", node=node, check_services=services.check_running
        ) as client,
        httpx.Client(
            base_url=f"http://127.0.0.1:{server_port}", timeout=5, trust_env=False
        ) as control,
    ):
        logging.info(
            "Task 2: Đã tải %s (%s bytes); JavaScript chạy cục bộ trong Node.js.",
            client.ready["module_url"],
            client.ready["module_bytes"],
        )
        for rtt, (scenario, expected), mode in product(RTTS, SCENARIOS.items(), MODES):
            group = []
            for iteration in range(1, iterations + 1):
                services.check_running()
                # Reset ngoai khoang do de moi luot A/B co cung trang thai dang ky.
                control.post("/api/test/reset").raise_for_status()
                payload = {
                    "fullName": "Nguyễn Văn A",
                    "email": expected.email,
                    "password": "password1",
                    "confirmPassword": "password1",
                }
                result = client.submit(payload, mode=mode, rtt=rtt)
                check_result(result, scenario, mode)
                group.append(
                    {
                        "rtt": rtt,
                        "scenario": scenario,
                        "mode": mode,
                        "iteration": iteration,
                        **{field: result[field] for field in MEASUREMENT_FIELDS},
                    }
                )
            rows.extend(group)
            logging.info(
                "[%s/%s] RTT=%4s ms | %-14s | %s | median=%8.3f ms | req=%s | HTTP=%s | PASS",
                len(rows),
                total,
                rtt,
                scenario,
                "A/server" if mode == "server" else "B/client",
                percentile([row["feedback_ms"] for row in group], 50),
                sum(row["http_request_count"] for row in group),
                result["http_status"] or "local",
            )
        services.check_running()
    return rows


def parse_options(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lab 01: CLI latency hiding experiment")
    parser.add_argument("--iterations", type=int, default=5, help="Lượt đo mỗi nhóm (mặc định 5)")
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "reports" / "demo-5", help="Thư mục báo cáo"
    )
    parser.add_argument("--server-port", type=int, default=3001, help="Cổng server (mặc định 3001)")
    parser.add_argument("--proxy-port", type=int, default=3000, help="Cổng proxy (mặc định 3000)")
    options = parser.parse_args(argv)
    if options.iterations < 1:
        parser.error("--iterations must be a positive integer")
    options.output_dir = options.output_dir.resolve()
    return options


def log_intro(iterations: int) -> None:
    logging.info("LAB 01 - ARCHITECTING LATENCY HIDING (CLI)")
    logging.info("Task 1: A/server kiểm tra đăng ký tại server, chịu round-trip.")
    logging.info("Task 2: B/client tải JavaScript và kiểm tra định dạng trước khi truyền.")
    logging.info("Task 3: Đo A/B và liên hệ 8 giả định sai của Peter Deutsch.")
    logging.info("Dữ liệu mẫu: fullName=Nguyễn Văn A; password=********; confirm=********")
    logging.info("Email: %s", " / ".join(scenario.email for scenario in SCENARIOS.values()))
    logging.info(
        "%s RTT × %s tình huống × %s chế độ × %s lượt = %s lượt đo; Ctrl+C để dừng.\n",
        len(RTTS),
        len(SCENARIOS),
        len(MODES),
        iterations,
        len(RTTS) * len(SCENARIOS) * len(MODES) * iterations,
    )


def run(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), interrupted)
    try:
        options = parse_options(argv)
        log_intro(options.iterations)
        rows = measure(
            options.iterations, server_port=options.server_port, proxy_port=options.proxy_port
        )
        summary = write_reports(rows, options.output_dir, options.iterations)
        logging.info("\nTask 3 - Tổng hợp đã kiểm chứng:\n%s", render_table(summary))
        logging.info("\nLiên hệ 8 giả định sai:")
        for name, impact, explanation in FALLACIES:
            logging.info("- %s: %s. %s", name, impact, explanation)
        logging.info(
            "\nPASS: %s lượt, %s nhóm, %s request đăng ký. Server/proxy/Node đã dừng.",
            len(rows),
            len(summary),
            sum(row["http_request_count"] for row in rows),
        )
        logging.info("Báo cáo: %s (benchmark.csv, summary.json, analysis.md)", options.output_dir)
        return 0
    except KeyboardInterrupt:
        logging.info("\nĐã ngắt lab và dừng các tiến trình; không xuất báo cáo chưa hoàn tất.")
        return 130
    except (OSError, ValueError, RuntimeError, httpx.HTTPError) as error:
        logging.error("Lab thất bại: %s", error)
        return 1


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
