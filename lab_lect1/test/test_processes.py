"""Kiem tra dung tien trinh dich vu va giai phong cong lang nghe."""

import os
import signal
import subprocess
import sys
import time

import httpx
import pytest

from latency_lab import ROOT
from latency_lab.processes import LabServices
from test.support import assert_ports_released, free_ports


def test_context_cleans_up_on_failure() -> None:
    ports = free_ports()
    with pytest.raises(RuntimeError, match="test interruption"):
        with LabServices(server_port=ports[0], proxy_port=ports[1]) as services:
            children = list(services.children)
            raise RuntimeError("test interruption")
    assert all(child.poll() is not None for child in children)
    assert_ports_released(ports)


def test_demo_interrupt_releases_both_ports(tmp_path) -> None:
    ports = free_ports()
    output = tmp_path / "demo.log"
    with output.open("wb") as stream:
        child = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "latency_lab.demo",
                "--output-dir",
                str(tmp_path / "reports"),
                "--server-port",
                str(ports[0]),
                "--proxy-port",
                str(ports[1]),
            ],
            cwd=ROOT,
            stdout=stream,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
    try:
        with httpx.Client(timeout=0.5, trust_env=False) as client:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                assert child.poll() is None, "Demo exited before it became ready"
                try:
                    if client.get(
                        f"http://127.0.0.1:{ports[1]}/api/health"
                    ).is_success and "/shared/validation.mjs (" in output.read_text(
                        encoding="utf-8"
                    ):
                        break
                except httpx.RequestError:
                    pass
                time.sleep(0.1)
            else:
                pytest.fail("Demo did not become ready")
        child.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
        assert child.wait(timeout=15) == 130
        assert_ports_released(ports)
        assert not (tmp_path / "reports").exists()
    finally:
        if child.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], check=False)
            else:
                child.terminate()
            child.wait(timeout=10)
