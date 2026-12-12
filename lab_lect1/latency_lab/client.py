"""Quan ly tien trinh may khach Node.js va thoi han cho phan hoi JSON Lines."""

import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from types import TracebackType
from typing import Any

from latency_lab.processes import stop_process
from latency_lab.server import ROOT


def find_node() -> str:
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node.js 20+ is required; install Node.js and add it to PATH")
    try:
        result = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=5, check=True
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError(f"Cannot run Node.js: {error}") from error
    version = re.fullmatch(r"v(\d+)\.\d+\.\d+\s*", result.stdout)
    if version is None or int(version[1]) < 20:
        raise RuntimeError("Node.js 20+ is required")
    return node


class NodeClient:
    def __init__(
        self,
        base_url: str,
        *,
        node: str | None = None,
        check_services: Callable[[], None] | None = None,
    ) -> None:
        self.base_url = base_url
        self.node = node
        self.check_services = check_services
        self.process: subprocess.Popen | None = None
        self.messages: queue.Queue[str | None] = queue.Queue()
        self.reader: threading.Thread | None = None
        self.ready: dict[str, Any] = {}

    def _read_output(self) -> None:
        assert self.process is not None and self.process.stdout is not None
        try:
            for line in self.process.stdout:
                self.messages.put(line)
        finally:
            self.messages.put(None)

    def _exchange(self, command: dict[str, Any]) -> dict[str, Any]:
        if self.process is None or self.process.poll() is not None:
            raise RuntimeError("Node client is not running")
        assert self.process.stdin is not None
        try:
            line = json.dumps(command, ensure_ascii=False, allow_nan=False) + "\n"
            self.process.stdin.write(line)
            self.process.stdin.flush()
        except (BrokenPipeError, OSError) as error:
            raise RuntimeError("Node client pipe closed") from error
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.check_services is not None:
                self.check_services()
            try:
                line = self.messages.get(timeout=0.1)
            except queue.Empty:
                continue
            if line is None:
                raise RuntimeError("Node client exited before returning a result")
            try:
                result = json.loads(line)
            except ValueError as error:
                raise RuntimeError("Node client returned invalid JSON") from error
            if not isinstance(result, dict):
                raise RuntimeError("Node client returned an invalid result")
            if result.get("type") == "fatal":
                raise RuntimeError(f"Node client failed: {result.get('message')}")
            return result
        raise RuntimeError("Node client timed out")

    def __enter__(self) -> "NodeClient":
        node = self.node or find_node()
        self.process = subprocess.Popen(
            [node, str(ROOT / "latency_lab" / "client.mjs")],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
        self.reader = threading.Thread(target=self._read_output, daemon=True)
        self.reader.start()
        try:
            self.ready = self._exchange({"operation": "init", "base_url": self.base_url})
            if self.ready.get("type") != "ready":
                raise RuntimeError("Node client did not initialize")
        except BaseException:
            self.stop()
            raise
        return self

    def submit(self, payload: Any, *, mode: str, rtt: float) -> dict[str, Any]:
        return self._exchange({"operation": "submit", "payload": payload, "mode": mode, "rtt": rtt})

    def stop(self) -> None:
        if self.process is not None:
            stop_process(self.process)
            if self.reader is not None:
                self.reader.join(timeout=2)
            for stream in (self.process.stdin, self.process.stdout):
                if stream is not None:
                    stream.close()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.stop()
