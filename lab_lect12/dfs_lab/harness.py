"""Điều phối bốn child process; client điều khiển qua stdin, RPC dữ liệu qua TCP."""

import json
import os
import queue
import socket
import subprocess
import sys
import threading
from pathlib import Path

from .protocol import LabError, rpc

ROOT = Path(__file__).resolve().parent.parent
CLIENTS = ("CLIENT_1", "CLIENT_2", "CLIENT_3")


class Cluster:
    def __init__(self, directory: Path, ttl=3.0, chunk_size=64, verbose=False):
        self.directory = Path(directory).resolve()
        self.ttl, self.chunk_size, self.verbose = ttl, chunk_size, verbose
        self.processes = {}
        self.queues = {}
        self.readers = []
        self.streams = []
        self.address = None
        self.cleanup_verified = False

    def _spawn(self, role, arguments):
        stream = None
        if not self.verbose:
            stream = (self.directory / f"{role}.stderr.log").open("wb")
            self.streams.append(stream)
        process = subprocess.Popen(
            [sys.executable, "-E", "-S", "-B", "-u", "-m", "dfs_lab", *arguments],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stream,
            text=True,
            encoding="utf-8",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        self.processes[role] = process
        output = queue.Queue()
        self.queues[role] = output

        def consume():
            for line in process.stdout:
                output.put(line)
            output.put(None)

        reader = threading.Thread(target=consume, daemon=True)
        reader.start()
        self.readers.append(reader)
        ready = self._receive(role, timeout=15)
        if not ready.get("ready") or ready.get("role") != role:
            raise LabError("STARTUP_FAILED", f"Invalid readiness message from {role}")
        return ready

    def _receive(self, role, timeout=8):
        try:
            line = self.queues[role].get(timeout=timeout)
        except queue.Empty as exc:
            raise LabError("PROCESS_TIMEOUT", f"No response from {role}") from exc
        if line is None:
            log = self.directory / f"{role}.stderr.log"
            detail = (
                log.read_text(encoding="utf-8", errors="replace")[-2000:]
                if log.exists()
                else ""
            )
            raise LabError("PROCESS_EXITED", f"{role} exited. {detail}")
        try:
            return json.loads(line)
        except ValueError as exc:
            raise LabError(
                "BAD_WORKER_OUTPUT", f"Invalid response from {role}: {line}"
            ) from exc

    def __enter__(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        try:
            arguments = [
                "server",
                "--port",
                "0",
                "--storage-dir",
                str(self.directory),
                "--chunk-size",
                str(self.chunk_size),
                "--worker",
            ]
            if self.verbose:
                arguments.append("--verbose")
            ready = self._spawn("SERVER", arguments)
            self.address = (ready["host"], ready["port"])
            for role in CLIENTS:
                arguments = [
                    "client",
                    "--id",
                    role,
                    "--port",
                    str(ready["port"]),
                    "--ttl",
                    str(self.ttl),
                    "--trace-dir",
                    str(self.directory / "trace"),
                    "--worker",
                ]
                if self.verbose:
                    arguments.append("--verbose")
                self._spawn(role, arguments)
            return self
        except BaseException:
            self.close()
            raise

    def __exit__(self, *_):
        self.close()

    def command(self, role, op, **fields):
        process = self.processes[role]
        try:
            process.stdin.write(
                json.dumps({"op": op, **fields}, ensure_ascii=False) + "\n"
            )
            process.stdin.flush()
        except OSError as exc:
            raise LabError("PROCESS_EXITED", f"Cannot send command to {role}") from exc
        response = self._receive(role)
        if not response.get("ok"):
            error = response["error"]
            raise LabError(error["code"], error["message"])
        return response["result"]

    def close(self):
        for role in CLIENTS:
            if role in self.processes and self.processes[role].poll() is None:
                try:
                    self.command(role, "EXIT")
                except (LabError, OSError):
                    pass
        if self.address and self.processes["SERVER"].poll() is None:
            try:
                rpc(self.address, "SHUTDOWN", timeout=1)
            except LabError:
                pass
        for process in self.processes.values():
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
        for reader in self.readers:
            reader.join(timeout=1)
        for process in self.processes.values():
            process.stdin.close()
            process.stdout.close()
        for stream in self.streams:
            stream.close()
        closed = True
        if self.address:
            with socket.socket() as probe:
                probe.settimeout(0.3)
                closed = probe.connect_ex(self.address) != 0
        self.cleanup_verified = (
            all(p.poll() is not None for p in self.processes.values()) and closed
        )
