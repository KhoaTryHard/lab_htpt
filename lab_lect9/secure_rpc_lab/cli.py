"""Lenh chay demo va ba terminal doc lap."""

import argparse
import json
import sys
from pathlib import Path

from .client import Client
from .config import Config, initialize
from .demo import run_demo
from .presentation import configure_utf8
from .scenarios import SCENARIOS
from .services import serve


def main(argv=None):
    configure_utf8()
    parser = argparse.ArgumentParser(
        description="Lect09 - Secure RPC & KDC Authentication Proxy Simulator"
    )
    commands = parser.add_subparsers(dest="command")
    demo = commands.add_parser(
        "demo", help="trình bày slide 40, sửa gói tin và chống phát lại"
    )
    demo.add_argument("--scenario", choices=[*SCENARIOS, "all"])
    demo.add_argument("--output-dir", type=Path)
    demo.add_argument("--quiet", action="store_true")
    init = commands.add_parser("init", help="sinh khóa và cấu hình cho ba vai trò")
    init.add_argument("--output-dir", type=Path, required=True)
    for name in ("kdc", "server", "client"):
        command = commands.add_parser(name)
        command.add_argument("--config", type=Path, required=True)
        if name != "client":
            command.add_argument(
                "--managed", action="store_true", help=argparse.SUPPRESS
            )
    args = parser.parse_args(argv)
    try:
        if args.command in (None, "demo"):
            summary = run_demo(
                getattr(args, "output_dir", None),
                getattr(args, "scenario", None),
                getattr(args, "quiet", False),
            )
            if getattr(args, "quiet", False):
                print(json.dumps(summary, ensure_ascii=False))
        elif args.command == "init":
            for role, path in initialize(args.output_dir).items():
                print(f"{role}: {path}")
        elif args.command == "client":
            with Client(
                Config.load(args.config, "Alice"), lambda line: print(line, flush=True)
            ) as client:
                written = client.rpc("Write", "Balance", 500)
                read = client.rpc("Read", "Balance")
                if not written.get("ok") or written != read:
                    raise RuntimeError("Write/Read verification failed")
                print(json.dumps(read, ensure_ascii=False))
        else:
            serve(
                Config.load(args.config, "KDC" if args.command == "kdc" else "Bob"),
                args.managed,
            )
        return 0
    except KeyboardInterrupt:
        print("Đã dừng theo yêu cầu người dùng.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"CHƯA ĐẠT: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
