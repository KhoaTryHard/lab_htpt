"""Khởi động, chờ HTTP sẵn sàng và thu hồi tiến trình trên Windows/Linux."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

from .auth import issue_token
from .config import Settings

ROOT = Path(__file__).resolve().parent.parent


class Service:
    def __init__(self, directory: Path, *, seed_demo=True):
        self.directory = directory.resolve()
        self.seed_demo = seed_demo
        self.settings = Settings.fresh()
        self.process = None
        self.client = None
        self.log = None
        self.port = None
        self.cleanup_verified = False
        self.forced_stop = False

    def __enter__(self):
        self.directory.mkdir(parents=True, exist_ok=False)
        self.config = self.directory / "runtime.json"
        self.settings.save(self.config)
        self.log = (self.directory / "server.log").open("wb")
        command = [
            sys.executable,
            "-X",
            "utf8",
            "-E",
            "-B",
            "-m",
            "order_service_lab",
            "serve",
            "--config",
            str(self.config),
            "--port",
            "0",
            "--runtime-dir",
            str(self.directory),
            "--parent-control",
        ]
        if self.seed_demo:
            command.append("--seed-demo")
        try:
            self.process = subprocess.Popen(
                command,
                cwd=ROOT,
                stdin=subprocess.PIPE,
                stdout=self.log,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    raise RuntimeError(
                        "Server exited before readiness; see "
                        + str(self.directory / "server.log")
                    )
                ready = self.directory / "ready.json"
                if ready.is_file():
                    data = json.loads(ready.read_text(encoding="utf-8"))
                    self.port = data["port"]
                    self.pid = data["pid"]
                    self.url = f"http://127.0.0.1:{self.port}"
                    try:
                        with httpx.Client(trust_env=False, timeout=0.5) as probe:
                            response = probe.get(self.url + "/health")
                        if response.status_code == 200 and response.json() == {
                            "ready": True
                        }:
                            self.client = httpx.Client(
                                base_url=self.url,
                                timeout=5,
                                trust_env=False,
                                headers={
                                    "Authorization": "Bearer "
                                    + issue_token(self.settings)
                                },
                            )
                            return self
                    except httpx.TransportError:
                        pass
                time.sleep(0.05)
            raise TimeoutError("Server readiness timed out")
        except BaseException:
            self.close()
            raise

    def event(self, response):
        request_id = response.headers["X-Request-ID"]
        path = self.directory / "trace.jsonl"
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if path.exists():
                for line in path.read_text(encoding="utf-8").splitlines():
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue  # Một dòng khác có thể đang được ghi đồng thời.
                    if event["request_id"] == request_id:
                        return event
            time.sleep(0.01)
        raise TimeoutError("Server trace not found for completed request")

    def close(self):
        if self.client:
            self.client.close()
        if self.process:
            try:
                if self.process.poll() is None:
                    try:
                        self.process.stdin.write(b"stop\n")
                        self.process.stdin.flush()
                    except (BrokenPipeError, OSError):
                        pass
                    try:
                        self.process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        self.forced_stop = True
                        self.process.kill()
                        self.process.wait(timeout=5)
            finally:
                self.process.stdin.close()
        if self.log:
            self.log.close()
        port_closed = True
        if self.port:
            with socket.socket() as probe:
                probe.settimeout(0.3)
                port_closed = probe.connect_ex(("127.0.0.1", self.port)) != 0
        self.cleanup_verified = bool(
            self.process and self.process.poll() is not None and port_closed
        )

    def __exit__(self, *_):
        self.close()
