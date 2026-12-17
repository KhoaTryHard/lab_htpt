"""Client chinh + hai subprocess KDC/Bob, readiness TCP va cleanup co bang chung."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from .client import Client
from .config import Config, initialize
from .protocol import request

ROOT = Path(__file__).resolve().parent.parent


def require(condition, description):
    if not condition:
        raise AssertionError(description)


class Cluster:
    def __init__(self, directory: Path, **options):
        self.directory = Path(directory).resolve()
        self.paths = initialize(self.directory, **options)
        self.config = Config.load(self.paths["Alice"])
        self.processes = {}
        self.streams = []
        self.cleanup_verified = False
        self.startup = {"process_ids": {"Alice": os.getpid()}, "ready": []}

    def __enter__(self):
        try:
            for role, command in (("KDC", "kdc"), ("Bob", "server")):
                stream = (self.directory / f"{role}.stdout.log").open("wb")
                self.streams.append(stream)
                self.processes[role] = subprocess.Popen(
                    [
                        sys.executable,
                        "-X",
                        "utf8",
                        "-E",
                        "-B",
                        "-u",
                        "-m",
                        "secure_rpc_lab",
                        command,
                        "--config",
                        str(self.paths[role]),
                        "--managed",
                    ],
                    cwd=ROOT,
                    stdin=subprocess.PIPE,
                    stdout=stream,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                self.startup["process_ids"][role] = self.processes[role].pid
            deadline = time.monotonic() + 15
            pending = set(self.processes)
            while pending and time.monotonic() < deadline:
                for role in sorted(pending):
                    process = self.processes[role]
                    if process.poll() is not None:
                        raise RuntimeError(
                            f"{role} exited; see {self.directory / (role + '.stdout.log')}"
                        )
                    try:
                        ready = request(
                            self.config.addresses[role], {"type": "PING"}, 0.2
                        )
                    except (OSError, EOFError, ValueError):
                        continue
                    if (
                        ready.get("ready")
                        and type(ready.get("pid")) is int
                        and ready.get("role") == role
                        and any(
                            event["event"] == "ready" and event["pid"] == ready["pid"]
                            for event in self.events(role)
                        )
                    ):
                        # Venv Windows co the dung launcher PID khac PID interpreter.
                        self.startup["process_ids"][role] = ready["pid"]
                        self.startup["ready"].append(role)
                        pending.remove(role)
                if pending:
                    time.sleep(0.02)
            require(not pending, f"readiness timed out: {pending}")
            require(
                len(set(self.startup["process_ids"].values())) == 3,
                "expected three processes",
            )
            return self
        except BaseException:
            self.close()
            raise

    def client(self, emit=None):
        return Client(self.config, emit)

    def events(self, role="Bob"):
        path = self.config.output / role / "trace.jsonl"
        if not path.exists():
            return []
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines(keepends=True)
            if line.endswith("\n")
        ]

    def rejection(self, reason, after=0, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            matches = [
                e
                for e in self.events()[after:]
                if e.get("event") == "rejected" and e.get("reason") == reason
            ]
            if matches:
                return matches[-1]
            time.sleep(0.01)
        raise AssertionError(
            f"Bob did not reject with {reason}: {self.events()[after:]}"
        )

    def read(self, key):
        with self.client() as client:
            return client.rpc("Read", key)

    def close(self):
        for process in self.processes.values():
            if process.poll() is None:
                try:
                    process.stdin.write(b"STOP\n")
                    process.stdin.flush()
                    process.wait(timeout=4)
                except (OSError, subprocess.TimeoutExpired):
                    if os.name == "nt":
                        subprocess.run(
                            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW,
                            timeout=5,
                        )
                    else:
                        process.kill()
                    process.wait(timeout=5)
            if process.stdin:
                process.stdin.close()
        for stream in self.streams:
            stream.close()
        ports_closed = True
        for address in self.config.addresses.values():
            with socket.socket() as sock:
                sock.settimeout(0.2)
                if sock.connect_ex(address) == 0:
                    ports_closed = False
        self.cleanup_verified = ports_closed and all(
            p.poll() is not None for p in self.processes.values()
        )
        require(
            self.cleanup_verified, "cleanup incomplete: process or TCP listener remains"
        )

    def __exit__(self, *args):
        self.close()
