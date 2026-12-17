"""Server HTTP thật; socket do OS cấp cổng để demo không bị tranh cổng."""

import json
import os
import socket
import sys
import threading
from pathlib import Path

import uvicorn

from .api import create_app
from .config import Settings


def serve(
    config: Path, *, port=8000, runtime_dir=None, seed_demo=False, parent_control=False
):
    settings = Settings.load(config)
    runtime = Path(runtime_dir) if runtime_dir else config.parent
    runtime.mkdir(parents=True, exist_ok=True)
    app = create_app(settings, seed_demo=seed_demo, trace_path=runtime / "trace.jsonl")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", port))
        listener.listen(128)
        actual_port = listener.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(app, log_level="error", access_log=False, lifespan="off")
        )
        if parent_control:
            # Pipe riêng của tiến trình cha, không mở endpoint STOP công khai.
            def control():
                sys.stdin.buffer.readline()
                server.should_exit = True

            threading.Thread(target=control, daemon=True).start()
        ready = runtime / "ready.json"
        temporary = runtime / "ready.tmp"
        temporary.write_text(
            json.dumps({"pid": os.getpid(), "port": actual_port}), encoding="utf-8"
        )
        temporary.replace(ready)
        print(f"[SERVER] http://127.0.0.1:{actual_port} | Swagger: /docs", flush=True)
        try:
            server.run(sockets=[listener])
        finally:
            ready.unlink(missing_ok=True)


def configure_utf8():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="strict")
