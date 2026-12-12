"""Quan ly vong doi server/proxy va giai phong tai nguyen sau phep do."""

import os
import socket
import subprocess
import sys
import time
from types import TracebackType

import httpx

from latency_lab import ROOT


def stop_process(child: subprocess.Popen) -> None:
    """Dung ca cay tien trinh con tren Windows de giai phong cong dich vu."""
    if child.poll() is None:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=10,
            )
        else:
            child.terminate()
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=5)


class LabServices:
    def __init__(
        self,
        *,
        server_port: int = 3001,
        proxy_port: int = 3000,
    ) -> None:
        self.server_port = server_port
        self.proxy_port = proxy_port
        self.children: list[subprocess.Popen] = []

    def check_running(self) -> None:
        for child in self.children:
            if child.poll() is not None:
                raise RuntimeError(f"Lab service exited unexpectedly (code {child.returncode})")

    def __enter__(self) -> "LabServices":
        if self.server_port == self.proxy_port:
            raise ValueError("SERVER_PORT and PROXY_PORT must differ")
        if any(not 1 <= port <= 65535 for port in (self.server_port, self.proxy_port)):
            raise ValueError("Service ports must be between 1 and 65535")
        # Kiem tra cong truoc khi spawn de tranh ket noi nham dich vu dang lang nghe.
        for port in (self.server_port, self.proxy_port):
            with socket.socket() as probe:
                try:
                    probe.bind(("127.0.0.1", port))
                except OSError as error:
                    raise RuntimeError(f"Port {port} is unavailable: {error}") from error
        env = {
            **os.environ,
            "SERVER_PORT": str(self.server_port),
            "PROXY_PORT": str(self.proxy_port),
            "ALLOW_TEST_RESET": "1",
            "PYTHONUTF8": "1",
        }
        try:
            for module in ("latency_lab.server", "latency_lab.proxy"):
                child = subprocess.Popen(
                    [sys.executable, "-m", module],
                    cwd=ROOT,
                    env=env,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
                )
                self.children.append(child)
            deadline = time.monotonic() + 15
            with httpx.Client(timeout=0.5, trust_env=False) as client:
                while time.monotonic() < deadline:
                    self.check_running()
                    try:
                        response = client.get(f"http://127.0.0.1:{self.proxy_port}/api/health")
                        if response.is_success and response.json().get("ok") is True:
                            return self
                    except (httpx.RequestError, ValueError):
                        pass
                    time.sleep(0.1)
            raise RuntimeError("Timed out waiting for lab services")
        except BaseException:
            self.stop()
            raise

    def stop(self) -> None:
        for child in reversed(self.children):
            stop_process(child)
        self.children.clear()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.stop()
