"""Kiem tra ma tran do, loi cau hinh va don tien trinh qua CLI."""

import csv
import json
import os
import socket
import subprocess
import sys
from unittest.mock import patch

import pytest

from latency_lab.benchmark import check_result, measure, parse_options
from latency_lab.client import find_node
from latency_lab.processes import LabServices, stop_process
from latency_lab.server import ROOT
from test.support import assert_ports_released, free_ports


def test_one_command_completes_matrix_and_exits(tmp_path) -> None:
    server_port, proxy_port = free_ports()
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "latency_lab.demo",
            "--iterations",
            "1",
            "--output-dir",
            str(tmp_path),
            "--server-port",
            str(server_port),
            "--proxy-port",
            str(proxy_port),
        ],
        cwd=ROOT,
        # Tham so CLI van duoc uu tien khi bien moi truong chua gia tri sai.
        env={**os.environ, "BENCH_ITERATIONS": "bad", "SERVER_PORT": "bad", "PROXY_PORT": "bad"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "24 lượt, 24 nhóm, 20 request" in result.stdout
    assert "Task 1" in result.stdout and "Task 2" in result.stdout and "Task 3" in result.stdout
    assert "password1" not in result.stdout
    assert "Traceback" not in result.stderr
    with (tmp_path / "benchmark.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 24
    assert sum(int(row["http_request_count"]) for row in rows) == 20
    assert sum(row["http_status"] == "" for row in rows) == 4
    assert len(json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))) == 24
    assert (tmp_path / "analysis.md").exists()
    assert not (tmp_path / "report.html").exists()
    assert_ports_released((server_port, proxy_port))


def test_cli_defaults_and_overrides(monkeypatch, tmp_path) -> None:
    for name in ("BENCH_ITERATIONS", "BENCH_OUTPUT_DIR", "SERVER_PORT", "PROXY_PORT", "RTT_MS"):
        monkeypatch.delenv(name, raising=False)
    default = parse_options([], demo=True)
    assert (default.iterations, default.server_port, default.proxy_port) == (30, 3001, 3000)
    assert parse_options([], demo=False).server_port == 3101
    monkeypatch.setenv("BENCH_ITERATIONS", "2")
    monkeypatch.setenv("BENCH_OUTPUT_DIR", str(tmp_path))
    assert parse_options([], demo=True).iterations == 2
    assert parse_options([], demo=True).output_dir == tmp_path
    assert parse_options(["--iterations", "3"], demo=True).iterations == 3


@pytest.mark.parametrize("value", ["0", "-1", "bad"])
def test_invalid_iterations_fail_before_startup(value) -> None:
    with pytest.raises(ValueError):
        parse_options(["--iterations", value], demo=True)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-1", "bad"])
def test_invalid_rtt_fails_before_startup(monkeypatch, value) -> None:
    monkeypatch.setenv("RTT_MS", value)
    with pytest.raises(ValueError):
        parse_options([], demo=True)


def test_reset_cannot_be_disabled_for_matrix(monkeypatch) -> None:
    monkeypatch.setenv("ALLOW_TEST_RESET", "0")
    with pytest.raises(ValueError, match="RESET"):
        parse_options([], demo=True)


def test_missing_or_old_node_fails_before_services_start() -> None:
    with patch("latency_lab.client.shutil.which", return_value=None):
        with patch("latency_lab.benchmark.LabServices") as services:
            with pytest.raises(RuntimeError, match="Node.js 20"):
                measure(1)
            services.assert_not_called()
    old_node = subprocess.CompletedProcess([], 0, stdout="v18.20.0\n")
    with patch("latency_lab.client.subprocess.run", return_value=old_node):
        with pytest.raises(RuntimeError, match="Node.js 20"):
            find_node()


@pytest.mark.parametrize("ports", [(0, 3000), (3001, 65536), (3000, 3000)])
def test_invalid_ports_start_no_children(ports) -> None:
    services = LabServices(server_port=ports[0], proxy_port=ports[1])
    with pytest.raises(ValueError):
        with services:
            pytest.fail("Invalid ports must not start services")
    assert not services.children


def test_occupied_port_does_not_start_or_stop_any_service() -> None:
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        services = LabServices(server_port=occupied.getsockname()[1])
        with pytest.raises(RuntimeError, match="Port"):
            with services:
                pytest.fail("Occupied port must fail startup")
        assert not services.children
        assert occupied.fileno() != -1


def test_service_exit_is_detected_and_remaining_child_is_cleaned_up() -> None:
    ports = free_ports()
    with pytest.raises(RuntimeError, match="exited unexpectedly"):
        with LabServices(server_port=ports[0], proxy_port=ports[1]) as services:
            children = list(services.children)
            stop_process(children[0])
            services.check_running()
    assert all(child.poll() is not None for child in children)
    assert_ports_released(ports)


def test_failed_measurement_cannot_be_reported_as_pass() -> None:
    with pytest.raises(RuntimeError, match="Unexpected result"):
        check_result(
            {"outcome": "success", "http_status": 201, "http_request_count": 1},
            "invalid_format",
            "client",
        )
