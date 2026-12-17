"""CLI demo, init cấu hình và chạy server/client thủ công."""

import argparse
import json
import signal
import sys
from datetime import datetime
from pathlib import Path

from .crypto import b64, new_key
from .demo import run_demo
from .policy import SAIGON


def configure_utf8():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def init_configs(output, port):
    output.mkdir(parents=True, exist_ok=False)
    credentials = {str(m): b64(new_key()) for m in range(1, 9)}
    config = {
        "capacity": 8,
        "port": port,
        "credentials": credentials,
        "roles": {str(m): "Publisher" if m == 1 else "Subscriber" for m in range(1, 9)},
        "trace": str((output / "trace/server.jsonl").resolve()),
    }
    (output / "server.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    for member in range(1, 9):
        client = {
            "member": member,
            "credential": credentials[str(member)],
            "address": ["127.0.0.1", port],
            "trace": str((output / f"trace/client-{member}.jsonl").resolve()),
        }
        (output / f"client-{member}.json").write_text(
            json.dumps(client, indent=2), encoding="utf-8"
        )
    print(
        f"Cấu hình bootstrap cục bộ: {output.resolve()}. Không nộp hoặc commit các file chứa khóa này."
    )


def main(argv=None):
    configure_utf8()
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    parser = argparse.ArgumentParser(description="Lab 10 - LKH / AES-256-GCM / ABAC")
    sub = parser.add_subparsers(dest="command")
    demo = sub.add_parser("demo")
    demo.add_argument("--scenario", choices=["slide39", "all"], default="slide39")
    demo.add_argument("--output-dir", type=Path)
    demo.add_argument("--quiet", action="store_true")
    init = sub.add_parser("init")
    init.add_argument("--output-dir", type=Path, default=Path("runs/manual"))
    init.add_argument("--port", type=int, default=56100)
    for name in ("server", "client"):
        command = sub.add_parser(name)
        command.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command in (None, "demo"):
            output = getattr(args, "output_dir", None) or Path("runs") / datetime.now(
                SAIGON
            ).strftime("%Y%m%d-%H%M%S-%f")
            quiet = getattr(args, "quiet", False)
            result = run_demo(
                output,
                emit=(lambda _: None) if quiet else print,
                extended=getattr(args, "scenario", "slide39") == "all",
            )
            if quiet:
                print(json.dumps(result, ensure_ascii=False))
            return 130 if result.get("interrupted") else 0 if result["passed"] else 1
        if args.command == "init":
            init_configs(args.output_dir, args.port)
            return 0
        config = json.loads(args.config.read_text(encoding="utf-8"))
        if args.command == "server":
            from .server import KeyServer

            server = KeyServer(config)
            print(
                f"[KEY_SERVER] TCP {server.address}; Ctrl+C để dừng. Đồng hồ thực Asia/Saigon."
            )
            try:
                server.serve()
            finally:
                server.close()
        else:
            from .client import GroupClient

            client = GroupClient(config)
            print(
                "Lệnh: status | join | leave | send <nội dung> | quit. Khởi động đủ 8 client trước Join/Leave."
            )
            try:
                while True:
                    line = input(f"CLIENT_{config['member']}> ").strip()
                    if line == "quit":
                        break
                    if line in ("join", "leave"):
                        result = client.request(line.upper())
                    elif line.startswith("send "):
                        result = client.request(
                            "MULTICAST", action="MULTICAST", payload=line[5:]
                        )
                    elif line == "status":
                        result = client.command({"command": "status"})
                    else:
                        print("Lệnh không hợp lệ")
                        continue
                    print(json.dumps(result, ensure_ascii=False))
            finally:
                client.close()
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
