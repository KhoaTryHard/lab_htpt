"""Demo mặc định và CLI điều khiển cụm thủ công."""

import argparse
import json
import sys
from pathlib import Path

from .config import Config
from .demo import run_demo
from .model import NODES, REPLICAS
from .protocol import request
from .proxy import Proxy
from .replica import Replica
from .scenarios import SCENARIOS


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        description="Lab 8: 5 TCP replicas, Gifford quorum, gossip and tombstones"
    )
    sub = result.add_subparsers(dest="command")
    demo = sub.add_parser("demo", help="Start, verify and clean up the cluster")
    demo.add_argument("--scenario", choices=("lab", "all", *SCENARIOS), default="lab")
    demo.add_argument("--output-dir", type=Path)
    demo.add_argument("--quiet", action="store_true")
    for name in (
        "replica",
        "proxy",
        "write",
        "read",
        "delete",
        "status",
        "gossip",
        "control",
        "stop",
    ):
        cmd = sub.add_parser(name)
        cmd.add_argument("--config", type=Path, default=Path("config.json"))
        if name == "replica":
            cmd.add_argument("--id", choices=REPLICAS, required=True)
        if name not in ("replica", "proxy"):
            cmd.add_argument("--request-id")
        if name in ("write", "read", "delete"):
            cmd.add_argument("--key", required=True)
            cmd.add_argument("--nr", type=int)
            cmd.add_argument("--nw", type=int)
            cmd.add_argument("--targets", nargs="+", choices=REPLICAS)
        if name == "write":
            cmd.add_argument("--value", required=True)
        if name in ("status", "gossip", "control", "stop"):
            cmd.add_argument("--node", choices=NODES, default="PROXY")
        if name == "gossip":
            cmd.add_argument("--peer", choices=REPLICAS, required=True)
        if name == "control":
            cmd.add_argument("--gossip", choices=("on", "off"))
            cmd.add_argument("--blocked", nargs="*", choices=REPLICAS)
            cmd.add_argument("--ack-delay", type=float)
            cmd.add_argument("--read-delay", type=float)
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
            node.run()
            return 0
        op = {"read": "GET", "write": "PUT", "delete": "DELETE"}.get(
            args.command, args.command.upper()
        )
        fields = {"op": op}
        for name in (
            "request_id",
            "key",
            "value",
            "nr",
            "nw",
            "targets",
            "peer",
            "blocked",
            "ack_delay",
            "read_delay",
        ):
            value = getattr(args, name, None)
            if value is not None:
                fields[name] = value
        if args.command == "control" and args.gossip is not None:
            fields["gossip"] = args.gossip == "on"
        response = request(
            config.addresses[getattr(args, "node", "PROXY")],
            fields,
            config.operation_timeout + 1,
        )
        print(json.dumps(response, indent=2, ensure_ascii=True))
        return 0 if response.get("ok") else 1
    except KeyboardInterrupt:
        print("Stopped by user", file=sys.stderr)
        return 130
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        RuntimeError,
        AssertionError,
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
