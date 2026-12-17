"""CLI demo tự chạy, server độc lập và client tương tác."""

import argparse
import json
import os
import shlex
import sys
from pathlib import Path

from .client import Client
from .demo import run_demo
from .harness import CLIENTS
from .protocol import LabError, decode_data, encode_data
from .server import serve
from .trace import Trace


def respond(result=None, error=None):
    value = {"ok": error is None}
    if error:
        value["error"] = {
            "code": getattr(error, "code", "BAD_REQUEST"),
            "message": str(error),
        }
    else:
        value["result"] = result
    return value


def run_client(args):
    trace = Trace(Path(args.trace_dir), args.id, args.verbose)
    client = Client((args.host, args.port), args.id, args.ttl, trace)
    trace.record("ready", ttl=args.ttl)
    if args.worker:
        worker_loop(client, trace)
    else:
        interactive_loop(client)
    trace.record("stopped")


def worker_loop(client: Client, trace: Trace) -> None:
    print(
        json.dumps({"ready": True, "role": client.client_id, "pid": os.getpid()}),
        flush=True,
    )
    for line in sys.stdin:
        try:
            command = json.loads(line)
            if not isinstance(command, dict):
                raise LabError("BAD_REQUEST", "Worker command must be an object")
            if command.get("op") == "EXIT":
                print(json.dumps(respond({"exiting": True})), flush=True)
                break
            trace.record("command", op=command.get("op"))
            result = client.execute(command)
            trace.record("command_complete", op=command.get("op"))
            response = respond(result)
        except (LabError, ValueError, KeyError, TypeError) as exc:
            trace.record("command_error", code=getattr(exc, "code", "BAD_REQUEST"))
            response = respond(error=exc)
        print(json.dumps(response, ensure_ascii=False), flush=True)


def interactive_loop(client: Client) -> None:
    print(
        f"[{client.client_id}] PID={os.getpid()}, TTL={client.ttl}s, server={client.address[0]}:{client.address[1]}"
    )
    print(
        "Commands: lookup PATH | open PATH | read | write TEXT | close | status | server-status"
    )
    print("          clear-cache | fail DataNode_2 | exit")
    while True:
        try:
            parts = shlex.split(input(f"{client.client_id}> "))
            if not parts:
                continue
            name, *values = parts
            if name.lower() == "exit":
                if any(entry.dirty for entry in client.cache.values()):
                    raise LabError("DIRTY_CACHE", "CLOSE the dirty file before exit")
                break
            op = name.upper().replace("-", "_")
            command = {"op": op}
            if op in ("LOOKUP", "OPEN"):
                command["path"] = values[0]
            elif op == "WRITE":
                command["data_b64"] = encode_data(" ".join(values).encode("utf-8"))
            elif op == "FAIL":
                command.update(op="FAIL_DATANODE", node=values[0])
            result = client.execute(command)
            if op == "READ":
                result["text"] = decode_data(result["data_b64"]).decode(
                    "utf-8", errors="replace"
                )
            print(json.dumps(respond(result), ensure_ascii=False, indent=2))
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except (LabError, ValueError, KeyError, IndexError) as exc:
            print(json.dumps(respond(error=exc), ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Lab12 DFS: VFS, cache and 2x replication"
    )
    sub = parser.add_subparsers(dest="mode")
    demo = sub.add_parser("demo", help="Run server and three clients automatically")
    demo.add_argument("--scenario", choices=("slide39", "all"), default="slide39")
    demo.add_argument("--output-dir")
    output = demo.add_mutually_exclusive_group()
    output.add_argument("--quiet", action="store_true")
    output.add_argument("--verbose", action="store_true")
    server = sub.add_parser("server")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=61200)
    server.add_argument("--storage-dir", default="runs/manual")
    server.add_argument("--chunk-size", type=int, default=64)
    server.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    server.add_argument("--verbose", action="store_true")
    client = sub.add_parser("client")
    client.add_argument("--id", choices=CLIENTS, required=True)
    client.add_argument("--host", default="127.0.0.1")
    client.add_argument("--port", type=int, default=61200)
    client.add_argument("--ttl", type=float, default=3.0)
    client.add_argument("--trace-dir", default="runs/manual/trace")
    client.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    client.add_argument("--verbose", action="store_true")
    return parser


def main(argv=None):
    for stream in (sys.stdout, sys.stderr, sys.stdin):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        if args.mode in (None, "demo"):
            result = run_demo(
                output=getattr(args, "output_dir", None),
                scenario=getattr(args, "scenario", "slide39"),
                quiet=getattr(args, "quiet", False),
                verbose=getattr(args, "verbose", False),
            )
            return 0 if result["passed"] else 130 if result.get("interrupted") else 1
        if args.mode == "server":
            serve(
                args.host,
                args.port,
                args.storage_dir,
                args.chunk_size,
                args.verbose,
                args.worker,
            )
        else:
            run_client(args)
        return 0
    except (LabError, ValueError, OSError) as exc:
        print(
            f"[ERROR] {getattr(exc, 'code', type(exc).__name__)}: {exc}",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        return 130
