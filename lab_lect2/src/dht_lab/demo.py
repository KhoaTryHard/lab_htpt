"""Quan ly cac tien trinh node demo, luu dinh danh va endpoint."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, TextIO

from .chord import NodeRef, hash_id
from .client import DhtClient
from .node import RemoteError


def choose_base_port(count: int = 5, preferred: int = 7101) -> int:
    """Tim dai cong trong tren ca hai IP loopback dung cho kich ban doi IP."""
    for attempt in range(100):
        held: list[socket.socket] = []
        try:
            if attempt == 0:
                base = preferred
            else:
                first = socket.socket()
                held.append(first)
                first.bind(("127.0.0.1", 0))
                base = first.getsockname()[1]
            if not 1 <= base <= 65536 - count:
                continue
            for host in ("127.0.0.1", "127.0.0.2"):
                for offset in range(count):
                    if attempt and host == "127.0.0.1" and offset == 0:
                        continue
                    probe = socket.socket()
                    held.append(probe)
                    if os.name == "nt":
                        probe.setsockopt(
                            socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1
                        )
                    probe.bind((host, base + offset))
            return base
        except OSError:
            pass
        finally:
            for probe in held:
                probe.close()
    raise OSError("could not find five free consecutive loopback ports")


class DemoManager:
    def __init__(
        self, directory: str | Path, base_port: int = 7101, count: int = 5
    ) -> None:
        if not 1 <= count <= 26 or not 1 <= base_port <= 65536 - count:
            raise ValueError("invalid node count or port range")
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.manifest = self.directory / "endpoints.json"
        saved = (
            json.loads(self.manifest.read_text(encoding="utf-8"))
            if self.manifest.exists()
            else {}
        )
        self.refs: dict[str, NodeRef] = {}
        for i in range(count):
            name = f"node-{chr(97 + i)}"
            host = saved.get(name, {}).get("host", "127.0.0.1")
            if host not in {"127.0.0.1", "127.0.0.2"}:
                raise ValueError("demo endpoints must be loopback addresses")
            self.refs[name] = NodeRef(
                name, hash_id(f"node:{name}"), host, base_port + i
            )
        self.children: dict[str, subprocess.Popen[bytes]] = {}
        self.process_history: list[subprocess.Popen[bytes]] = []
        self.logs: dict[str, TextIO] = {}
        self._save()

    def _save(self) -> None:
        temporary = self.manifest.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({n: r.to_dict() for n, r in self.refs.items()}, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.manifest)

    def running(self, name: str) -> bool:
        return name in self.children and self.children[name].poll() is None

    @staticmethod
    def check_port(ref: NodeRef) -> None:
        with socket.socket() as probe:
            if os.name == "nt":
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            probe.bind((ref.host, ref.port))

    async def start_all(self) -> None:
        for ref in self.refs.values():
            self.check_port(ref)
        try:
            for name in self.refs:
                await self.start_node(name)
        except BaseException:
            await self.close()
            raise

    async def start_node(self, name: str) -> dict[str, Any]:
        ref = self.refs[name]
        if self.running(name):
            raise ValueError(f"{name} is already running")
        self.check_port(ref)
        peers = [r for n, r in self.refs.items() if n != name and self.running(n)]
        bootstrap = ",".join(f"{r.host}:{r.port}" for r in peers)
        if name in self.logs:
            self.logs.pop(name).close()
        log = (self.directory / f"{name}.log").open("a", encoding="utf-8")
        self.logs[name] = log
        package_root = Path(__file__).resolve().parent.parent
        env = {
            **os.environ,
            "PYTHONPATH": str(package_root),
            "PYTHONUTF8": "1",
            "PYTHONUNBUFFERED": "1",
        }
        command = [
            sys.executable,
            "-B",
            "-m",
            "dht_lab.cli",
            "node",
            "start",
            "--name",
            name,
            "--host",
            ref.host,
            "--advertised-host",
            ref.host,
            "--port",
            str(ref.port),
            "--data-dir",
            str(self.directory / name),
            "--bootstrap",
            bootstrap,
            "--bits",
            "32",
            "--replicas",
            "3",
            "--managed-stdin",
        ]
        child = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=log,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        self.children[name] = child
        self.process_history.append(child)
        client = DhtClient([ref])
        deadline = time.monotonic() + 45
        try:
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError(
                        f"{name} exited with {child.returncode}; see {name}.log"
                    )
                try:
                    status = await client.rpc(ref, {"op": "STATUS"}, timeout=0.5)
                    if status.get("ready"):
                        self.refs[name] = NodeRef(
                            name,
                            status["node_id"],
                            ref.host,
                            ref.port,
                            status["revision"],
                        )
                        self._save()
                        return status
                except (OSError, asyncio.TimeoutError):
                    pass
                await asyncio.sleep(0.1)
            raise TimeoutError(f"{name} did not become ready")
        except BaseException:
            await self.stop_node(name)
            raise

    async def stop_node(self, name: str) -> dict[str, Any]:
        child = self.children.get(name)
        if child is not None:
            if child.poll() is None:
                with contextlib.suppress(OSError):
                    child.stdin.write(b"stop\n")
                    child.stdin.flush()
                deadline = time.monotonic() + 4
                while child.poll() is None and time.monotonic() < deadline:
                    await asyncio.sleep(0.05)
                if child.poll() is None:
                    child.terminate()
                try:
                    await asyncio.to_thread(child.wait, 3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    await asyncio.to_thread(child.wait, 3)
            if child.stdin:
                child.stdin.close()
        if name in self.logs:
            self.logs.pop(name).close()
        return {"name": name, "stopped": True}

    async def change_ip(self, name: str) -> dict[str, Any]:
        old = self.refs[name]
        if not self.running(name):
            raise ValueError("start the node before changing its IP")
        new = NodeRef(
            name,
            old.node_id,
            "127.0.0.2" if old.host == "127.0.0.1" else "127.0.0.1",
            old.port,
            old.revision,
        )
        self.check_port(new)
        await self.stop_node(name)
        self.refs[name] = new
        self._save()
        await self.start_node(name)
        survivors = [r for n, r in self.refs.items() if n != name and self.running(n)]
        if not survivors:
            raise RuntimeError("IP change requires a surviving seed")
        client = DhtClient(survivors)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                resolved = await client.lookup(name)
                record = resolved["record"]
                if (
                    record["host"] == new.host
                    and record["node_id"] == old.node_id
                    and record["revision"] > old.revision
                ):
                    return {
                        "name": name,
                        "before": old.to_dict(),
                        "after": self.refs[name].to_dict(),
                        "resolution": resolved,
                    }
            except (OSError, asyncio.TimeoutError, RemoteError):
                pass
            await asyncio.sleep(0.25)
        raise TimeoutError(
            f"{name} started at its new IP but peer lookup has not converged"
        )

    async def close(self) -> None:
        errors = []
        for name in reversed(list(self.refs)):
            try:
                await self.stop_node(name)
            except Exception as exc:
                errors.append(f"{name}: {exc}")
        if errors:
            raise RuntimeError("process cleanup failed: " + "; ".join(errors))
