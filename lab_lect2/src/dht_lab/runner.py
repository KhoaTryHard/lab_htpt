"""Chay demo va benchmark, luu ket qua tung buoc va don tien trinh da tao."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import benchmark
from .chord import NodeRef
from .client import DhtClient
from .demo import DemoManager, choose_base_port
from .protocol import encode_message
from .readiness import wait_for_nodes

ROOT = Path(__file__).resolve().parents[2]
LOCAL_TIMEZONE = timezone(timedelta(hours=7))
STEPS = (
    ("prepare", "Chuẩn bị cổng và dữ liệu"),
    ("ring", "Khởi động 5 node và kiểm tra hội tụ"),
    ("registry", "Đăng ký và tra cứu tên"),
    ("messaging", "Gửi tin, ACK và chống trùng"),
    ("failure", "Dừng owner registry và tiếp tục gửi tin"),
    ("relocation", "Đổi IP, giữ identity và inbox"),
    ("benchmark", "Benchmark finger và successor-only"),
    ("cleanup", "Dọn các tiến trình của lượt demo"),
)


def save_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(path)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


class LabRun:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        run_id = (
            datetime.now(LOCAL_TIMEZONE).strftime("%Y%m%d-%H%M%S")
            + "-"
            + uuid.uuid4().hex[:8]
        )
        self.directory = args.output_dir.resolve() / run_id
        self.directory.mkdir(parents=True)
        self.manager: DemoManager | None = None
        self.transcript = (self.directory / "run.log").open("a", encoding="utf-8")
        self.report: dict[str, Any] = {
            "run_id": run_id,
            "started_at": datetime.now(LOCAL_TIMEZONE).isoformat(),
            "status": "RUNNING",
            "python": sys.version,
            "directory": str(self.directory),
            "benchmark_config": {
                "nodes": args.benchmark_nodes,
                "queries": args.queries,
                "runs": args.runs,
                "bits": 32,
                "mode": "natural",
                "execution": "real TCP nodes in one event loop; maintenance paused after convergence",
            },
            "steps": [
                {"id": key, "title": title, "status": "PENDING"} for key, title in STEPS
            ],
        }
        if args.rpc_demo:
            self.report["steps"] = [s for s in self.report["steps"]
                                    if s["id"] in {"prepare", "ring", "registry", "cleanup"}]
            self.report.pop("benchmark_config")
        self.record: dict[str, Any] = {}
        self.message_ids: list[str] = []
        self.results: list[dict[str, Any]] = []
        if not args.rpc_demo:
            save_json(self.directory / "benchmark.json", self.results)
        self.save()

    def save(self) -> None:
        save_json(self.directory / "demo.json", self.report)

    def say(self, message: str) -> None:
        print(message, flush=True)
        self.transcript.write(message + "\n")
        self.transcript.flush()

    async def step(self, key: str, operation: Callable[[], Awaitable[Any]]) -> Any:
        entry = next(item for item in self.report["steps"] if item["id"] == key)
        entry["status"] = "RUNNING"
        self.say(f"\n[{key}] {entry['title']} ...")
        self.save()
        started = time.perf_counter()
        try:
            result = await operation()
            entry.update(status="PASS", evidence=result)
            self.say(f"[PASS] {entry['title']}")
            return result
        except BaseException as exc:
            status = (
                "CANCELLED"
                if isinstance(exc, (asyncio.CancelledError, KeyboardInterrupt))
                else "FAIL"
            )
            entry.update(
                status=status,
                error={
                    "code": getattr(exc, "code", type(exc).__name__),
                    "message": str(exc),
                },
            )
            self.say(f"[{status}] {entry['title']}: {exc or 'Đã ngắt lượt chạy'}")
            raise
        finally:
            entry["elapsed_seconds"] = round(time.perf_counter() - started, 3)
            self.save()

    def client(self, exclude: set[str] | None = None) -> DhtClient:
        return DhtClient(
            [
                ref
                for name, ref in self.manager.refs.items()
                if name not in (exclude or set()) and self.manager.running(name)
            ]
        )

    async def inbox(self) -> list[dict[str, Any]]:
        client = DhtClient([self.manager.refs["node-c"]])
        try:
            return (await client.messages())["messages"]
        finally:
            await client.stop()

    def show_lookup(self, result: dict[str, Any]) -> None:
        record = result["record"]
        self.say(
            f"  {record['name']} -> {record['host']}:{record['port']}; "
            f"ID={record['node_id']}; revision={record['revision']}; owner={result['owner']['name']}\n"
            f"  trace={' -> '.join(result['trace'])}; hops={result['hops']}; "
            f"record_reads={result['record_reads']}; RPC={result['rpc_count']}"
        )

    async def prepare(self) -> dict[str, Any]:
        base = (
            self.args.base_port
            if self.args.base_port is not None
            else choose_base_port()
        )
        self.manager = DemoManager(self.directory / "data", base)
        for ref in self.manager.refs.values():
            self.manager.check_port(ref)
        changed = self.manager.refs["node-c"]
        self.manager.check_port(
            NodeRef(changed.name, changed.node_id, "127.0.0.2", changed.port)
        )
        self.say(f"  Python {sys.version.split()[0]}; TCP ports {base}-{base + 4}")
        return {"base_port": base, "data_directory": str(self.manager.directory)}

    async def ring(self) -> dict[str, Any]:
        await self.manager.start_all()
        await wait_for_nodes(
            list(self.manager.refs.values()), timeout=90, stable_rounds=2
        )
        statuses = []
        for name, ref in self.manager.refs.items():
            status = await self.client().rpc(ref, {"op": "STATUS"})
            statuses.append(status)
            self.say(
                f"  {name} PID={self.manager.children[name].pid} ID={status['node_id']} "
                f"predecessor={status['predecessor']['name']} successor={status['successor']['name']} "
                f"fingers={len(status['fingers'])}"
            )
        return {"stable_rounds": 2, "statuses": statuses}

    async def registry(self) -> dict[str, Any]:
        client = self.client(exclude={"node-c"})
        try:
            ref = self.manager.refs["node-c"]
            registration = await client.register(
                ref.name, ref.host, ref.port, ref.node_id, ref.revision
            )
            require(
                registration["acknowledgements"] >= 2,
                "registration lacks owner/replica ACK",
            )
            if self.args.rpc_demo:
                seed = client.seeds[0]
                request = {"op": "RESOLVE", "name": ref.name, "request_id": uuid.uuid4().hex}
                frame = encode_message(request)
                self.say(f"[RPC SEND] client -> {seed.name} | {len(frame)-4} bytes JSON | "
                         f"{frame[4:].decode('utf-8')}")
                start = time.perf_counter()
                result = await client.rpc(seed, request)
                elapsed = (time.perf_counter() - start) * 1000
                self.say(f"[RPC RECV] {seed.name} -> client | {elapsed:.3f} ms | "
                         f"{json.dumps(result, ensure_ascii=False)}")
            else:
                result = await client.lookup("node-c")
            self.record = registration["record"]
            require(
                result["record"] == self.record, "lookup returned a different record"
            )
            require(result["record_reads"] <= 3, "lookup exceeded three replicas")
            self.show_lookup(result)
            return {"registration": registration, "lookup": result}
        finally:
            await client.stop()

    async def send(self, client: DhtClient, label: str) -> dict[str, Any]:
        message_id = f"{self.report['run_id']}-{label}"
        result = await client.send(
            "node-c", "cli-demo", f"Lab02: {label}", message_id, deadline=30
        )
        require(
            result.get("delivered") and not result["ack"]["duplicate"],
            "new message was not committed",
        )
        self.message_ids.append(message_id)
        self.say(f"  ACK message_id={message_id}")
        return result

    async def messaging(self) -> dict[str, Any]:
        client = self.client(exclude={"node-c"})
        try:
            first = await self.send(client, "initial")
            before = await self.inbox()
            duplicate = await client.send(
                "node-c", "cli-demo", "Lab02: initial", self.message_ids[0], deadline=30
            )
            after = await self.inbox()
            require(
                duplicate["ack"]["duplicate"], "resend was not recognized as duplicate"
            )
            require(before == after and len(after) == 1, "duplicate changed inbox")
            require(
                after[0]["message_id"] == self.message_ids[0],
                "inbox is missing the committed message",
            )
            self.say("  Gửi lại cùng ID: duplicate=true; inbox vẫn có 1 tin")
            return {"first": first, "duplicate": duplicate, "inbox": after}
        finally:
            await client.stop()

    async def failure(self) -> dict[str, Any]:
        client = self.client(exclude={"node-c"})
        try:
            initial = await client.lookup("node-c")
            owner = initial["owner"]["name"]
            require(
                owner != "node-c", "failure demo must keep the message recipient online"
            )
            self.say(f"  Dừng owner registry {owner}; node-c vẫn hoạt động")
            await self.manager.stop_node(owner)
            survivor = self.client(exclude={owner, "node-c"})
            try:
                await wait_for_nodes(
                    [ref for name, ref in self.manager.refs.items() if name != owner],
                    timeout=90,
                )
                resolved = await survivor.lookup("node-c")
                require(
                    resolved["record"] == self.record,
                    "owner failure lost registry record",
                )
                delivered = await self.send(survivor, "owner-offline")
                self.show_lookup(resolved)
                require(
                    {m["message_id"] for m in await self.inbox()}
                    == set(self.message_ids),
                    "inbox missing delivered messages",
                )
            finally:
                await survivor.stop()
            await self.manager.start_node(owner)
            await wait_for_nodes(list(self.manager.refs.values()), timeout=90)
            return {
                "stopped_owner": owner,
                "lookup": resolved,
                "delivery": delivered,
                "recovered": True,
            }
        finally:
            await client.stop()

    async def relocation(self) -> dict[str, Any]:
        before_messages = await self.inbox()
        changed = await self.manager.change_ip("node-c")
        await wait_for_nodes(list(self.manager.refs.values()), timeout=90)
        before, after = changed["before"], changed["after"]
        require(
            before["host"] != after["host"] and before["port"] == after["port"],
            "IP did not change at the same port",
        )
        require(
            before["name"] == after["name"] and before["node_id"] == after["node_id"],
            "identity changed",
        )
        require(
            after["revision"] > before["revision"], "endpoint revision did not increase"
        )
        require(await self.inbox() == before_messages, "restart lost or changed inbox")
        client = self.client(exclude={"node-c"})
        try:
            resolved = await client.lookup("node-c")
            require(resolved["record"] == after, "peer lookup returned stale endpoint")
            self.show_lookup(resolved)
            delivered = await self.send(client, "new-ip")
            messages = await self.inbox()
            require(
                {m["message_id"] for m in messages} == set(self.message_ids),
                "inbox did not preserve all three messages",
            )
            self.say(
                f"  {before['host']} -> {after['host']}; ID giữ nguyên; inbox={len(messages)} tin"
            )
            return {
                **changed,
                "peer_lookup": resolved,
                "delivery": delivered,
                "inbox": messages,
            }
        finally:
            await client.stop()

    async def benchmarks(self) -> dict[str, Any]:
        await self.manager.close()
        self.say(
            "  TCP thật trong cùng event loop; hội tụ tự nhiên rồi tạm dừng maintenance."
        )
        self.say(
            "  Lượt  Node  Hop finger  Hop successor  Finger ms  Successor ms  Lookup ms  Lỗi"
        )
        for run_index in range(1, self.args.runs + 1):
            for count in self.args.benchmark_nodes:
                self.say(
                    f"  Đang chạy lượt {run_index}/{self.args.runs}, {count} node, {self.args.queries} truy vấn/nhánh ..."
                )
                self.report["benchmark_current"] = {"run": run_index, "nodes": count}
                self.save()
                result = {
                    "run": run_index,
                    **await benchmark.run(
                        count,
                        self.args.queries,
                        32,
                        "natural",
                        progress=lambda message: self.say("    " + message),
                    ),
                }
                self.results.append(result)
                save_json(self.directory / "benchmark.json", self.results)
                finger, linear, resolve = (
                    result["finger"],
                    result["successor_baseline"],
                    result["resolve"],
                )
                self.say(
                    f"  {run_index:>4} {count:>5} {finger['avg_hops']:>11.3f} {linear['avg_hops']:>14.3f} "
                    f"{finger['avg_ms']:>10.3f} {linear['avg_ms']:>13.3f} {resolve['avg_ms']:>10.3f} {result['errors']:>4}"
                )
                require(
                    result["errors"] == 0,
                    f"benchmark run={run_index} nodes={count} reported errors",
                )
                require(
                    all(
                        result[branch]["samples"] == self.args.queries
                        for branch in ("finger", "successor_baseline", "resolve")
                    ),
                    "benchmark samples missing",
                )
        return {
            "configurations": len(self.results),
            "errors": sum(r["errors"] for r in self.results),
            "file": "benchmark.json",
        }

    async def cleanup(self) -> dict[str, Any]:
        if self.manager is None:
            return {"processes": [], "all_stopped": True}
        await self.manager.close()
        processes = [
            {"pid": child.pid, "returncode": child.poll()}
            for child in self.manager.process_history
        ]
        require(
            all(item["returncode"] is not None for item in processes),
            "owned process still running",
        )
        return {"processes": processes, "all_stopped": True}

    async def run(self) -> int:
        started = time.perf_counter()
        code = 0
        self.say("LAB 02 - MINI-DHT REGISTRY & MESSAGING - CLI")
        self.say(f"Kết quả lượt chạy: {self.directory}")
        try:
            for key in ("prepare", "ring", "registry"):
                await self.step(key, getattr(self, key))
            if not self.args.rpc_demo:
                for key in ("messaging", "failure", "relocation"):
                    await self.step(key, getattr(self, key))
                await self.step("benchmark", self.benchmarks)
        except (asyncio.CancelledError, KeyboardInterrupt):
            code = 130
        except Exception as exc:
            code = 1
            self.report["error"] = {
                "code": getattr(exc, "code", type(exc).__name__),
                "message": str(exc),
            }
            logging.exception("Lab demo failed")
        finally:
            cleanup_task = asyncio.create_task(self.step("cleanup", self.cleanup))
            try:
                try:
                    await asyncio.shield(cleanup_task)
                except asyncio.CancelledError:
                    code = 130
                    await cleanup_task
            except Exception:
                if code != 130:
                    code = 1
                logging.exception("Lab cleanup failed")
            for entry in self.report["steps"]:
                if entry["status"] == "PENDING":
                    entry["status"] = "SKIPPED"
            self.report.update(
                status="PASS" if code == 0 else "CANCELLED" if code == 130 else "FAIL",
                exit_code=code,
                elapsed_seconds=round(time.perf_counter() - started, 3),
                finished_at=datetime.now(LOCAL_TIMEZONE).isoformat(),
            )
            self.save()
            label = "KẾT QUẢ RPC" if self.args.rpc_demo else "KẾT QUẢ TOÀN LAB"
            self.say(f"\n{label}: " + self.report["status"])
            for entry in self.report["steps"]:
                self.say(f"  [{entry['status']}] {entry['title']}")
            self.say(f"Bằng chứng: {self.directory / 'demo.json'}")
            if not self.args.rpc_demo:
                self.say(f"Benchmark: {self.directory / 'benchmark.json'}")
            self.say(f"Nhật ký: {self.directory / 'run.log'}")
            self.transcript.close()
        return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Chạy toàn bộ Lab 02 bằng CLI, không cần cài thêm thư viện."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "reports" / "runs",
        help="parent directory for unique run results",
    )
    parser.add_argument(
        "--base-port",
        type=int,
        help="require this starting port; default automatically selects free ports",
    )
    parser.add_argument(
        "--benchmark-nodes", type=int, nargs="+", default=[4, 8, 16]
    )
    parser.add_argument("--queries", type=int, default=100)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--rpc-demo", action="store_true", help="Chỉ chạy đăng ký và RPC RESOLVE")
    args = parser.parse_args(argv)
    if args.queries < 1 or args.runs < 1 or any(n < 2 for n in args.benchmark_nodes):
        parser.error("queries/runs must be positive; benchmark nodes must be >= 2")
    if args.base_port is not None and not 1 <= args.base_port <= 65531:
        parser.error("base-port must be in 1..65531")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        lab = LabRun(args)
        handler = logging.FileHandler(lab.directory / "run.log", encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )
        logging.getLogger().addHandler(handler)
        try:
            return asyncio.run(lab.run())
        finally:
            logging.getLogger().removeHandler(handler)
            handler.close()
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
