"""CLI demo một lệnh và điều khiển thủ công; lỗi trả mã thoát khác 0."""

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path

from .config import NODES, Config
from .model import MODES, REPLICAS
from .protocol import request
from .scenarios import SCENARIOS, run_demo
from .service import Proxy, Replica


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        description="Lab 7: Client-Centric Session Proxy (4 TCP processes)"
    )
    sub = result.add_subparsers(dest="command")
    demo = sub.add_parser("demo", help="Start, verify and clean up a complete cluster")
    demo.add_argument("--scenario", choices=("lab", "all", *SCENARIOS), default="lab")
    demo.add_argument("--output-dir", type=Path)
    demo.add_argument("--quiet", action="store_true", help="Print only JSON")
    for name in (
        "replica",
        "proxy",
        "session",
        "write",
        "read",
        "status",
        "replicate",
        "stop",
    ):
        cmd = sub.add_parser(name)
        cmd.add_argument("--config", type=Path, default=Path("config.json"))
        if name == "replica":
            cmd.add_argument("--id", choices=REPLICAS, required=True)
        if name in ("session", "write", "read"):
            cmd.add_argument("--session", default="client")
        if name == "session":
            cmd.add_argument("--guarantees", choices=MODES)
        if name in ("write", "read", "replicate"):
            cmd.add_argument("--server", choices=REPLICAS, required=True)
        if name in ("write", "read"):
            cmd.add_argument("--key", required=True)
        if name == "write":
            values = cmd.add_mutually_exclusive_group(required=True)
            values.add_argument("--value", help="String value")
            values.add_argument("--value-json", help="JSON value, e.g. 42 or [1,2]")
        if name == "read":
            cmd.add_argument("--recovery", choices=("fetch", "wait"), default="fetch")
        if name in ("status", "stop"):
            cmd.add_argument("--node", choices=NODES, default="PROXY")
        if name not in ("replica", "proxy"):
            cmd.add_argument(
                "--request-id", help="Reuse the same ID to retry the same write"
            )
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command in (None, "demo"):
            result = run_demo(
                getattr(args, "scenario", "lab"),
                getattr(args, "output_dir", None),
                getattr(args, "quiet", False),
            )
            if getattr(args, "quiet", False):
                print(json.dumps(result, ensure_ascii=True))
            return 0 if result["passed"] else 1
        config = Config.load(args.config)
        if args.command in ("proxy", "replica"):
            node = (
                Proxy(config) if args.command == "proxy" else Replica(config, args.id)
            )
            asyncio.run(node.run())
            return 0
        fields = {
            "op": args.command.upper(),
            "request_id": args.request_id or uuid.uuid4().hex,
        }
        for name in ("session", "server", "key", "guarantees", "recovery"):
            value = getattr(args, name, None)
            if value is not None:
                fields[name] = value
        if args.command == "write":
            fields["value"] = (
                json.loads(args.value_json)
                if args.value_json is not None
                else args.value
            )
        target = (
            args.server
            if args.command == "replicate"
            else getattr(args, "node", "PROXY")
        )
        result = asyncio.run(
            request(config.addresses[target], fields, config.operation_timeout + 2)
        )
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0 if result.get("ok") else 1
    except KeyboardInterrupt:
        print("Stopped by user", file=sys.stderr)
        return 130
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        RuntimeError,
        TimeoutError,
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
