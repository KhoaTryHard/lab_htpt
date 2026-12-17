"""Tạo cụm TCP thật, quan sát bằng RPC và thu hồi toàn bộ child process."""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

from .config import Config
from .model import NODES, REPLICAS
from .protocol import request

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def require(condition: bool, description: str) -> None:
    if not condition:
        raise AssertionError(description)


class Cluster:
    def __init__(self, directory: Path, **options) -> None:
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        sockets = []
        try:
            for _ in NODES:
                sock = socket.socket()
                sock.bind(("127.0.0.1", 0))
                sockets.append(sock)
            addresses = {
                node: {"host": "127.0.0.1", "port": sock.getsockname()[1]}
                for node, sock in zip(NODES, sockets, strict=True)
            }
        finally:
            for sock in sockets:
                sock.close()
        self.path = self.directory / "config.json"
        self.path.write_text(
            json.dumps(
                {"addresses": addresses, "output": "trace", "gossip": False, **options},
                indent=2,
            ),
            encoding="utf-8",
        )
        self.config = Config.load(self.path)
        self.processes: dict[str, subprocess.Popen] = {}
        self.streams = {}
        self.ready_nodes: list[str] = []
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

    def start_all(self) -> None:
        for node in (*REPLICAS, "PROXY"):
            command = [
                sys.executable,
                "-E",
                "-S",
                "-B",
                "-u",
                "-m",
                "gossip_quorum_lab",
                "proxy" if node == "PROXY" else "replica",
                "--config",
                str(self.path),
            ]
            if node != "PROXY":
                command.extend(["--id", node])
            stream = (self.directory / f"{node}.stdout.log").open("wb")
            self.streams[node] = stream
            process = subprocess.Popen(
                command,
                cwd=PROJECT_ROOT,
                stdout=stream,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW
                if sys.platform == "win32"
                else 0,
            )
            self.processes[node] = process

        # Mở đủ sáu process trước khi chờ; một node chậm không trì hoãn việc mở peer.
        pending = set(NODES)
        deadline = time.monotonic() + 20
        while pending and time.monotonic() < deadline:
            for node in NODES:
                if node not in pending:
                    continue
                if self.processes[node].poll() is not None:
                    raise RuntimeError(f"{node} exited: {self.diagnostics()}")
                try:
                    response = request(
                        self.config.addresses[node], {"op": "PING"}, timeout=0.2
                    )
                except (OSError, ValueError):
                    continue
                if response.get("ready") and response.get("node") == node:
                    pending.remove(node)
                    self.ready_nodes.append(node)
            if pending:
                time.sleep(0.025)
        require(
            not pending, f"Nodes not ready: {sorted(pending)}; {self.diagnostics()}"
        )

    def call(self, node: str, op: str, **fields) -> dict:
        return request(
            self.config.addresses[node],
            {"op": op, **fields},
            self.config.operation_timeout + 1,
        )

    def control(self, node: str, **fields) -> None:
        result = self.call(node, "CONTROL", **fields)
        require(result.get("ok"), str(result))

    def store(self, node: str) -> dict:
        result = self.call(node, "STATUS")
        require(result.get("ok"), str(result))
        return result["store"]

    def wait(self, predicate, description: str, timeout: float = 10.0):
        deadline = time.monotonic() + timeout
        last_error = None
        while time.monotonic() < deadline:
            try:
                result = predicate()
                if result:
                    return result
            except (OSError, TimeoutError) as exc:
                last_error = exc
            time.sleep(0.04)
        raise AssertionError(
            f"Timed out: {description}; {last_error}; {self.diagnostics()}"
        )

    def events(self, node: str) -> list[dict]:
        path = self.config.output / node / "trace.jsonl"
        if not path.exists():
            return []
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines(keepends=True)
            if line.endswith("\n")
        ]

    def diagnostics(self) -> str:
        return "\n".join(
            f"{node}: {(self.directory / f'{node}.stdout.log').read_text(encoding='utf-8', errors='replace')}"
            for node in self.processes
        )

    def stop(self, node: str, crash: bool = False) -> None:
        process = self.processes.get(node)
        if process is None or process.poll() is not None:
            return
        try:
            if crash:
                process.kill()
            else:
                self.call(node, "STOP")
            process.wait(timeout=4)
        except (OSError, TimeoutError, subprocess.TimeoutExpired):
            process.kill()
            process.wait(timeout=5)

    def close(self) -> None:
        errors = []
        for node in NODES:
            try:
                self.stop(node)
            except (OSError, subprocess.SubprocessError) as exc:
                errors.append(str(exc))
        for stream in self.streams.values():
            stream.close()
        ports_closed = True
        for address in self.config.addresses.values():
            with socket.socket() as sock:
                sock.settimeout(0.1)
                if sock.connect_ex(address) == 0:
                    ports_closed = False
        self.cleanup_verified = (
            not errors
            and ports_closed
            and all(p.poll() is not None for p in self.processes.values())
        )
        if not self.cleanup_verified:
            raise RuntimeError(f"cleanup failed: {errors}; ports_closed={ports_closed}")
