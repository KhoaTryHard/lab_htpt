"""Kiem tra lenh form web, loi dich vu va don tien trinh khi ngat."""

import os
import signal
import socket
import subprocess
import sys
import time
from unittest.mock import patch

import httpx
import pytest

from latency_lab import ROOT
from latency_lab.processes import stop_process
from latency_lab.web import parse_options, run
from test.support import assert_ports_released, free_ports


def test_web_options() -> None:
    options = parse_options([])
    assert (options.server_port, options.proxy_port) == (3001, 3000)
    options = parse_options(["--server-port", "3101", "--proxy-port", "3100"])
    assert (options.server_port, options.proxy_port) == (3101, 3100)


def test_web_reports_service_failure_and_cleans_up() -> None:
    previous = {name: signal.getsignal(getattr(signal, name)) for name in ("SIGINT", "SIGTERM")}
    if hasattr(signal, "SIGBREAK"):
        previous["SIGBREAK"] = signal.getsignal(signal.SIGBREAK)
    try:
        with patch("latency_lab.web.LabServices") as services:
            services.return_value.__enter__.return_value.check_running.side_effect = RuntimeError(
                "Lab service exited unexpectedly"
            )
            assert run([]) == 1
            services.return_value.__exit__.assert_called_once()
    finally:
        for name, handler in previous.items():
            signal.signal(getattr(signal, name), handler)


@pytest.mark.parametrize("ports", [(0, 3000), (3001, 65536), (3000, 3000)])
def test_web_rejects_invalid_ports(ports) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "latency_lab.web",
            "--server-port",
            str(ports[0]),
            "--proxy-port",
            str(ports[1]),
        ],
        cwd=ROOT,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 1


def test_web_occupied_port_keeps_existing_listener() -> None:
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        port = occupied.getsockname()[1]
        result = subprocess.run(
            [sys.executable, "-m", "latency_lab.web", "--proxy-port", str(port)],
            cwd=ROOT,
            capture_output=True,
            timeout=10,
        )
        assert result.returncode == 1
        assert b"unavailable" in result.stdout
        assert occupied.fileno() != -1


def test_web_serves_form_and_interrupt_releases_ports(tmp_path) -> None:
    ports = free_ports()
    output = tmp_path / "web.log"
    with output.open("wb") as stream:
        child = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "latency_lab.web",
                "--server-port",
                str(ports[0]),
                "--proxy-port",
                str(ports[1]),
            ],
            cwd=ROOT,
            stdout=stream,
            stderr=subprocess.STDOUT,
            # Khong co Node trong PATH: form web van khoi dong duoc.
            env={**os.environ, "PATH": "", "ALLOW_TEST_RESET": "0", "SERVER_PORT": "bad"},
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{ports[1]}", timeout=0.5, trust_env=False
        ) as api:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                assert child.poll() is None, output.read_text(encoding="utf-8")
                try:
                    page = api.get("/")
                    if page.status_code == 200 and "Ctrl+C" in output.read_text(encoding="utf-8"):
                        break
                except httpx.RequestError:
                    pass
                time.sleep(0.1)
            else:
                pytest.fail("Web form did not become ready")
            assert "Registration form" in page.text
            assert api.get("/app.js").status_code == 200
            assert api.get("/styles.css").status_code == 200
            assert api.get("/shared/validation.mjs").status_code == 200
            assert api.post("/api/test/reset").json() == {"ok": True}
        child.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
        assert child.wait(timeout=15) == 130
        assert_ports_released(ports)
    finally:
        stop_process(child)
