"""Server VFS/Metadata Manager duy nhất, DataNode là các thư mục mô phỏng."""

import json
import os
import socketserver
import threading
from pathlib import Path

from .protocol import LabError, decode_data, encode_data, receive_frame, send_frame
from .storage import FILE_PATH, INITIAL_DATA, FileSystem
from .trace import Trace


class DFSServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, storage: FileSystem, trace: Trace):
        self.storage = storage
        self.trace = trace
        super().__init__(address, Handler)

    def dispatch(self, op, request):
        if op == "PING":
            return {"ready": True, "pid": os.getpid()}
        if op == "LOOKUP":
            return self.storage.lookup(request["path"])
        if op == "GETATTR":
            return self.storage.attrs(request["handle"])
        if op == "READ":
            data, attrs = self.storage.read(request["handle"])
            return {"data_b64": encode_data(data), "attrs": attrs}
        if op == "WRITE":
            attrs = self.storage.write(
                request["handle"], decode_data(request["data_b64"])
            )
            self.trace.record("write_committed", **attrs)
            return attrs
        if op == "STATUS":
            return self.storage.status()
        if op == "FAIL_DATANODE":
            result = self.storage.fail_node(request["node"])
            for repair in result["repairs"]:
                self.trace.record(
                    "replica_restored", failed_node=request["node"], **repair
                )
            if result["under_replicated"]:
                self.trace.record("under_replicated", chunks=result["under_replicated"])
            return result
        if op == "SHUTDOWN":
            threading.Thread(target=self.shutdown, daemon=True).start()
            return {"stopping": True}
        raise LabError("BAD_OPERATION", f"Unknown RPC: {op}")


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        request_id, op = None, None
        try:
            request = receive_frame(self.request)
            request_id, op = request.get("request_id"), request.get("op")
            if (
                not isinstance(request_id, str)
                or not request_id
                or len(request_id) > 128
                or not isinstance(op, str)
            ):
                raise LabError("BAD_REQUEST", "request_id and op must be strings")
            self.server.trace.record("rpc_receive", request_id=request_id, op=op)
            result = self.server.dispatch(op, request)
            response = {"request_id": request_id, "ok": True, "result": result}
        except (KeyError, TypeError) as exc:
            response = self.error(
                request_id, "BAD_REQUEST", f"Invalid or missing field: {exc}"
            )
        except LabError as exc:
            response = self.error(request_id, exc.code, str(exc))
        except OSError as exc:
            response = self.error(request_id, "IO_ERROR", str(exc))
        self.server.trace.record(
            "rpc_send",
            request_id=request_id,
            op=op,
            ok=response["ok"],
            error=response.get("error"),
        )
        try:
            send_frame(self.request, response)
        except (OSError, LabError):
            pass  # Peer đã ngắt; lỗi được quan sát phía client qua timeout/EOF.

    @staticmethod
    def error(request_id, code, message):
        return {
            "request_id": request_id,
            "ok": False,
            "error": {"code": code, "message": message},
        }


def serve(host, port, directory, chunk_size=64, verbose=False, worker=False):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if any((directory / "storage").glob("DataNode_*/*")):
        raise LabError(
            "OUTPUT_NOT_EMPTY", "Use a fresh storage directory for a new server"
        )
    trace = Trace(directory / "trace", "SERVER", verbose=verbose)
    storage = FileSystem(directory / "storage", chunk_size=chunk_size)
    storage.create(FILE_PATH, INITIAL_DATA)
    with DFSServer((host, port), storage, trace) as server:
        actual_host, actual_port = server.server_address
        ready = {
            "ready": True,
            "role": "SERVER",
            "pid": os.getpid(),
            "host": actual_host,
            "port": actual_port,
        }
        trace.record("ready", address=[actual_host, actual_port])
        (directory / "address.json").write_text(
            json.dumps(ready, indent=2), encoding="utf-8"
        )
        if worker:
            print(json.dumps(ready), flush=True)
        else:
            print(
                f"[SERVER] PID={os.getpid()} TCP {actual_host}:{actual_port}",
                flush=True,
            )
            print(f"[SERVER] Storage: {storage.root.resolve()}", flush=True)
        try:
            server.serve_forever(poll_interval=0.05)
        except KeyboardInterrupt:
            pass
        finally:
            (directory / "final-status.json").write_text(
                json.dumps(storage.status(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            trace.record("stopped")
