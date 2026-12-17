"""Một lệnh demo, hoặc init/token/serve để thao tác thủ công."""

import argparse
import json
import sys
from pathlib import Path

from .auth import issue_token
from .config import Settings
from .contract import validate_contract, yaml_text
from .demo import run_demo
from .server import configure_utf8, serve


def main(argv=None):
    configure_utf8()
    parser = argparse.ArgumentParser(
        description="Lect11 - RESTful Order Management Service"
    )
    commands = parser.add_subparsers(dest="command")
    demo = commands.add_parser("demo", help="Run live HTTP demo")
    demo.add_argument("--scenario", choices=["all", "slide39"], default="all")
    demo.add_argument("--output-dir", type=Path)
    demo.add_argument("--quiet", action="store_true")
    init = commands.add_parser("init", help="Create a new local JWT configuration")
    init.add_argument("--config", type=Path, default=Path("runs/manual/runtime.json"))
    token = commands.add_parser(
        "token", help="Issue a lab JWT from local configuration"
    )
    token.add_argument("--config", type=Path, default=Path("runs/manual/runtime.json"))
    token.add_argument("--subject", default="student")
    server = commands.add_parser("serve", help="Serve the HTTP API on localhost")
    server.add_argument("--config", type=Path, default=Path("runs/manual/runtime.json"))
    server.add_argument("--port", type=int, default=8000)
    server.add_argument("--runtime-dir", type=Path)
    server.add_argument("--seed-demo", action="store_true")
    server.add_argument("--parent-control", action="store_true", help=argparse.SUPPRESS)
    export = commands.add_parser(
        "export-openapi", help="Validate and export OpenAPI 3.0.3 YAML"
    )
    export.add_argument("--output", type=Path, default=Path("openapi.yaml"))
    args = parser.parse_args(argv)
    try:
        if args.command in (None, "demo"):
            summary = run_demo(
                scenario=getattr(args, "scenario", "all"),
                output=getattr(args, "output_dir", None),
                quiet=getattr(args, "quiet", False),
            )
            if getattr(args, "quiet", False):
                print(json.dumps(summary, ensure_ascii=False))
        elif args.command == "init":
            Settings.fresh().save(args.config)
            print(f"[CONFIG] {args.config.resolve()}")
        elif args.command == "token":
            print(issue_token(Settings.load(args.config), args.subject))
        elif args.command == "serve":
            if not 0 <= args.port <= 65535:
                raise ValueError("Port must be between 0 and 65535")
            serve(
                args.config,
                port=args.port,
                runtime_dir=args.runtime_dir,
                seed_demo=args.seed_demo,
                parent_control=args.parent_control,
            )
        else:
            validate_contract()
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(yaml_text(), encoding="utf-8", newline="\n")
            print(f"[OPENAPI] 3.0.3 validated: {args.output.resolve()}")
        return 0
    except KeyboardInterrupt:
        print("[DỪNG] Đã nhận Ctrl+C.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"[LỖI] {exc}", file=sys.stderr)
        return 1
