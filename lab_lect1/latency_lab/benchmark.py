"""Do tac dong cua kiem tra du lieu tai may khach den do tre phan hoi."""

import argparse
import logging
import math
import os
import signal
import sys
from pathlib import Path
from types import FrameType
from typing import Any

import httpx

from latency_lab.client import NodeClient, find_node
from latency_lab.processes import LabServices
from latency_lab.proxy import parse_rtt
from latency_lab.reporting import (
    CSV_FIELDS,
    FALLACIES,
    MODES,
    RTTS,
    SCENARIOS,
    percentile,
    render_table,
    write_reports,
)
from latency_lab.server import ROOT

SCENARIO_DATA = {
    "invalid_format": "broken",
    "valid": "bench-valid@example.test",
    "duplicate": "taken@example.test",
}
EXPECTED_RESULTS = {
    "invalid_format": ("server-error", 422, "VALIDATION_ERROR"),
    "valid": ("success", 201, None),
    "duplicate": ("server-error", 409, "EMAIL_EXISTS"),
}


def interrupted(_signum: int, _frame: FrameType | None) -> None:
    raise KeyboardInterrupt


def check_result(result: dict[str, Any], scenario: str, mode: str) -> None:
    local = scenario == "invalid_format" and mode == "client"
    if local:
        expected_outcome, expected_status, expected_code = (
            "client-validation-error",
            None,
            "LOCAL_VALIDATION_ERROR",
        )
    else:
        expected_outcome, expected_status, expected_code = EXPECTED_RESULTS[scenario]
    if (
        result.get("outcome") != expected_outcome
        or result.get("http_status") != expected_status
        or result.get("http_request_count") != (0 if local else 1)
        or result.get("code") != expected_code
    ):
        raise RuntimeError(f"Unexpected result for {scenario}/{mode}: {result}")
    feedback = result.get("feedback_ms")
    if not isinstance(feedback, (int, float)) or not math.isfinite(feedback) or feedback < 0:
        raise RuntimeError(f"Invalid feedback measurement: {feedback}")
    for field in ("request_body_bytes", "response_body_bytes"):
        value = result.get(field)
        if not isinstance(value, int) or (value != 0 if local else value <= 0):
            raise RuntimeError(f"Invalid {field}: {value}")


def measure(
    iterations: int,
    *,
    server_port: int = 3101,
    proxy_port: int = 3100,
    rtt_ms: float = 0,
) -> list[dict[str, Any]]:
    if iterations < 1:
        raise ValueError("iterations must be a positive integer")
    node = find_node()
    rows: list[dict[str, Any]] = []
    total = len(RTTS) * len(SCENARIOS) * len(MODES) * iterations
    with LabServices(server_port=server_port, proxy_port=proxy_port, rtt_ms=rtt_ms) as services:
        with (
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
            for rtt in RTTS:
                for scenario, email in SCENARIO_DATA.items():
                    for mode in MODES:
                        group = []
                        for iteration in range(1, iterations + 1):
                            services.check_running()
                            control.post("/api/test/reset").raise_for_status()
                            data = {
                                "fullName": "Nguyễn Văn A",
                                "email": email,
                                "password": "password1",
                                "confirmPassword": "password1",
                            }
                            result = client.submit(data, mode=mode, rtt=rtt)
                            check_result(result, scenario, mode)
                            row = {
                                "rtt": rtt,
                                "scenario": scenario,
                                "mode": mode,
                                "iteration": iteration,
                                **{field: result[field] for field in CSV_FIELDS[4:]},
                            }
                            rows.append(row)
                            group.append(row)
                        median = percentile([row["feedback_ms"] for row in group], 50)
                        label = "A/server" if mode == "server" else "B/client"
                        logging.info(
                            "[%s/%s] RTT=%4s ms | %-14s | %s | median=%8.3f ms | "
                            "req=%s | HTTP=%s | PASS",
                            len(rows),
                            total,
                            rtt,
                            scenario,
                            label,
                            median,
                            sum(row["http_request_count"] for row in group),
                            result["http_status"] or "local",
                        )
            services.check_running()
    return rows


def parse_options(argv: list[str] | None, *, demo: bool) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lab 01: CLI latency hiding experiment")
    parser.add_argument("--iterations", help="Lượt đo mỗi nhóm (mặc định 30)")
    parser.add_argument("--output-dir", help="Thư mục báo cáo (mặc định reports/)")
    parser.add_argument("--server-port", help="Cổng server")
    parser.add_argument("--proxy-port", help="Cổng proxy")
    options = parser.parse_args(argv)
    # Tham so CLI duoc uu tien hon bien moi truong.
    options.iterations = int(options.iterations or os.environ.get("BENCH_ITERATIONS", "30"))
    if options.iterations < 1:
        raise ValueError("BENCH_ITERATIONS / --iterations must be a positive integer")
    options.output_dir = Path(
        options.output_dir or os.environ.get("BENCH_OUTPUT_DIR", str(ROOT / "reports"))
    ).resolve()
    options.server_port = int(
        options.server_port or os.environ.get("SERVER_PORT", "3001" if demo else "3101")
    )
    options.proxy_port = int(
        options.proxy_port or os.environ.get("PROXY_PORT", "3000" if demo else "3100")
    )
    options.rtt_ms = parse_rtt(os.environ.get("RTT_MS", "0"))
    if os.environ.get("ALLOW_TEST_RESET", "1") != "1":
        raise ValueError("The experiment requires ALLOW_TEST_RESET=1 to isolate each measurement")
    return options


def run(argv: list[str] | None = None, *, demo: bool = False) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), interrupted)
    try:
        options = parse_options(argv, demo=demo)
        logging.info("LAB 01 - ARCHITECTING LATENCY HIDING (CLI)")
        logging.info("Task 1: A/server kiểm tra đăng ký tại server, chịu round-trip.")
        logging.info("Task 2: B/client tải JavaScript và kiểm tra định dạng trước khi truyền.")
        logging.info("Task 3: Đo A/B và liên hệ 8 giả định sai của Peter Deutsch.")
        logging.info("Dữ liệu mẫu: fullName=Nguyễn Văn A; password=********; confirm=********")
        logging.info("Email: broken / bench-valid@example.test / taken@example.test")
        logging.info(
            "%s RTT × %s tình huống × %s chế độ × %s lượt = %s lượt đo; Ctrl+C để dừng.\n",
            len(RTTS),
            len(SCENARIOS),
            len(MODES),
            options.iterations,
            len(RTTS) * len(SCENARIOS) * len(MODES) * options.iterations,
        )
        rows = measure(
            options.iterations,
            server_port=options.server_port,
            proxy_port=options.proxy_port,
            rtt_ms=options.rtt_ms,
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
