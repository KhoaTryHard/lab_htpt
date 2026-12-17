"""Khởi động/thu hồi 4 tiến trình; quan sát bằng RPC và trace, không sửa store."""

import asyncio
import json
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

from .config import NODES, Config
from .protocol import request

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


class Cluster:
    def __init__(self, directory: Path, **options) -> None:
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.config_path = self.directory / "config.json"
        sockets = []
        try:
            for _ in NODES:
                sock = socket.socket()
                sock.bind(("127.0.0.1", 0))
                sockets.append(sock)
            addresses = {
                name: {"host": "127.0.0.1", "port": sock.getsockname()[1]}
                for name, sock in zip(NODES, sockets, strict=True)
            }
        finally:
            for sock in sockets:
                sock.close()
        data = {
            "addresses": addresses,
            "output": "trace",
            "replication": False,
            "operation_timeout": 1.5,
            "peer_timeout": 0.3,
            "sync_interval": 0.025,
            "replication_delay": 0.3,
            "batch_size": 64,
            **options,
        }
        self.config_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        self.config = Config.load(self.config_path)
        self.processes: dict[str, subprocess.Popen] = {}
        self.streams = {}
        self.cleanup_verified = False

    def __enter__(self) -> "Cluster":
        try:
            self.start_all()
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def call(self, node: str, op: str, **fields) -> dict:
        return asyncio.run(self.acall(node, op, **fields))

    async def acall(self, node: str, op: str, **fields) -> dict:
        return await request(
            self.config.addresses[node],
            {"op": op, "request_id": uuid.uuid4().hex, **fields},
            self.config.operation_timeout + 2,
        )

    def start_all(self) -> None:
        for node in (*NODES[1:], "PROXY"):
            command = [
                sys.executable,
                "-E",
                "-S",
                "-B",
                "-u",
                "-m",
                "session_proxy_lab",
                "proxy" if node == "PROXY" else "replica",
                "--config",
                str(self.config_path),
            ]
            if node != "PROXY":
                command += ["--id", node]
            stream = (self.directory / f"{node}.stdout.log").open("wb")
            self.streams[node] = stream
            self.processes[node] = subprocess.Popen(
                command,
                cwd=PROJECT_ROOT,
                stdout=stream,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW
                if sys.platform == "win32"
                else 0,
            )
            try:
                self.wait(lambda: self.call(node, "PING").get("ready"), f"{node} ready")
            except Exception as exc:
                raise RuntimeError(
                    f"{node} failed to start: {self.diagnostics()}"
                ) from exc

    def wait(self, predicate, description: str, timeout: float = 8.0):
        deadline = time.monotonic() + timeout
        last_error = None
        while time.monotonic() < deadline:
            try:
                result = predicate()
                if result:
                    return result
            except (OSError, TimeoutError) as exc:
                last_error = exc
            time.sleep(0.025)
        raise AssertionError(f"Timed out waiting for {description}; {last_error}")

    def events(self, node: str) -> list[dict]:
        path = self.config.output / node / "trace.jsonl"
        if not path.exists():
            return []
        # Writer có thể đang ghi dòng cuối; chỉ đọc các record hoàn chỉnh.
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        return [json.loads(line) for line in lines if line.endswith("\n")]

    def diagnostics(self) -> str:
        return "\n".join(
            f"{node}: {(self.directory / f'{node}.stdout.log').read_text(encoding='utf-8', errors='replace')}"
            for node in self.processes
        )

    def stop(self, node: str) -> None:
        process = self.processes.get(node)
        if process is None:
            return
        if process.poll() is None:
            try:
                self.call(node, "STOP")
                process.wait(timeout=4)
            except (OSError, TimeoutError, subprocess.TimeoutExpired):
                if sys.platform == "win32":
                    subprocess.run(
                        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                        capture_output=True,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        timeout=5,
                    )
                else:
                    process.kill()
                process.wait(timeout=5)

    def close(self) -> None:
        errors = []
        for node in NODES:
            try:
                self.stop(node)
            except (OSError, TimeoutError, subprocess.SubprocessError) as exc:
                errors.append(f"{node}: {exc}")
        for stream in self.streams.values():
            stream.close()
        ports_closed = True
        for address in self.config.addresses.values():
            with socket.socket() as sock:
                sock.settimeout(0.15)
                if sock.connect_ex(address) == 0:
                    ports_closed = False
        self.cleanup_verified = (
            not errors
            and ports_closed
            and all(p.poll() is not None for p in self.processes.values())
        )
        if not self.cleanup_verified:
            raise RuntimeError(
                f"Cluster cleanup failed: {errors}; ports_closed={ports_closed}"
            )
