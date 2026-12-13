"""Do hieu nang dinh tuyen finger va successor tren cac node TCP cung event loop."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from dht_lab.chord import NodeRef, hash_id, successor_for
from dht_lab.client import DhtClient
from dht_lab.node import Node, RemoteError
from dht_lab.readiness import topology_errors, wait_for_nodes
from dht_lab.telemetry import measure_rpc


def _same_identity(left: NodeRef, right: NodeRef) -> bool:
    return (left.name, left.node_id) == (right.name, right.node_id)


def ring_is_stable(nodes: list[Node]) -> bool:
    return not topology_errors([node.status() for node in nodes])


async def prime_stable_ring(nodes: list[Node]) -> None:
    """Gan topology chuan de doi chieu trong che do snapshot."""
    await pause_maintenance(nodes)
    refs = [node.ring_descriptor for node in nodes]
    ordered = sorted(refs, key=lambda ref: ref.node_id)
    for node in nodes:
        node.known_refs = {(ref.name, ref.node_id): ref for ref in refs}
        index = ordered.index(node.ring_descriptor)
        node.predecessor = ordered[(index - 1) % len(ordered)]
        node.successor = successor_for(node.node_id + 1, refs, node.bits)
        node.successor_list = [
            ordered[(index + offset) % len(ordered)]
            for offset in range(1, min(node.max_successor_replicas, len(refs) - 1) + 1)
        ]
        if not node.successor_list:
            node.successor_list = [node.self_ref]
        node.fingers = [
            {
                "index": finger_index,
                "start": (node.node_id + (1 << finger_index)) % node.ring_size,
                "node": successor_for(
                    node.node_id + (1 << finger_index), refs, node.bits
                ),
            }
            for finger_index in range(node.bits)
        ]
    if not ring_is_stable(nodes):
        raise AssertionError("benchmark oracle did not produce a stable ring")


async def pause_maintenance(nodes: list[Node]) -> None:
    tasks = [task for node in nodes for task in node._tasks]
    for node in nodes:
        node._tasks.clear()
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        raise ValueError("no samples")
    return sorted(values)[
        max(0, min(len(values) - 1, math.ceil(len(values) * fraction) - 1))
    ]


def summary(samples: list[tuple[float, int, int, int]]) -> dict[str, float | int]:
    if not samples:
        raise RuntimeError("benchmark produced no successful samples")
    return {
        "samples": len(samples),
        "avg_ms": statistics.mean(s[0] for s in samples),
        "p95_ms": percentile([s[0] for s in samples], 0.95),
        "avg_hops": statistics.mean(s[1] for s in samples),
        "max_hops": max(s[1] for s in samples),
        "avg_rpc": statistics.mean(s[2] for s in samples),
        "avg_record_reads": statistics.mean(s[3] for s in samples),
        "max_record_reads": max(s[3] for s in samples),
    }


async def run(
    node_count: int,
    queries: int,
    bits: int,
    mode: str = "natural",
    progress: Callable[[str], None] | None = None,
) -> dict[str, object]:
    if node_count < 2 or queries < 1 or not 1 <= bits <= 32:
        raise ValueError("nodes >= 2, queries >= 1, bits in 1..32 required")
    planned_ids = [hash_id(f"node:node-{i}", bits) for i in range(node_count)]
    if len(set(planned_ids)) != node_count:
        raise ValueError("identifier collision; increase --bits")

    def notify(message: str) -> None:
        if progress is not None:
            progress(message)
        else:
            print(message, file=sys.stderr, flush=True)

    with tempfile.TemporaryDirectory(prefix="mini-dht-benchmark-") as temp:
        nodes: list[Node] = []
        try:
            started = time.perf_counter()
            for i in range(node_count):
                node = Node(
                    f"node-{i}",
                    host="127.0.0.1",
                    port=0,
                    storage_dir=Path(temp) / f"node-{i}",
                    bits=bits,
                    bootstrap=[nodes[0].self_ref] if nodes else [],
                )
                nodes.append(node)
                await node.start(register=False)
            if mode == "snapshot":
                await prime_stable_ring(nodes)
            else:
                await wait_for_nodes([node.self_ref for node in nodes], timeout=90)
            convergence_seconds = time.perf_counter() - started
            notify(f"nodes={node_count} converged in {convergence_seconds:.1f}s")
            for node in nodes:
                await node.register_self()
            notify(f"nodes={node_count} registry ready")
            # Tam dung bao tri de luu luong nen khong anh huong phep do RPC.
            await pause_maintenance(nodes)
            notify(f"nodes={node_count} measuring")
            if not ring_is_stable(nodes):
                raise AssertionError("topology changed before measurement")
            refs = [node.self_ref for node in nodes]
            expected_records = {
                node.name: {
                    "name": node.name,
                    "node_id": node.node_id,
                    "host": node.advertised_host,
                    "port": node.port,
                    "revision": node.endpoint_revision,
                }
                for node in nodes
            }
            rng = random.Random(20260920)
            finger_samples, linear_samples, resolve_samples = [], [], []
            failures = {"finger": 0, "successor_baseline": 0, "resolve": 0}
            for i in range(queries):
                key = rng.randrange(1 << bits)
                source = nodes[rng.randrange(node_count)]
                expected = successor_for(key, refs, bits)
                pair = []
                for label, method in (
                    ("finger", source.find_successor),
                    ("successor_baseline", source.find_successor_linear),
                ):
                    try:
                        with measure_rpc() as count:
                            tick = time.perf_counter()
                            result = await method(key)
                            elapsed = (time.perf_counter() - tick) * 1000
                        if not _same_identity(
                            NodeRef.from_dict(result["node"]), expected
                        ):
                            raise AssertionError(f"{label} returned incorrect owner")
                        pair.append((elapsed, int(result["hops"]), count["count"], 0))
                    except (OSError, asyncio.TimeoutError, RemoteError):
                        failures[label] += 1
                        pair.append(None)
                if all(sample is not None for sample in pair):
                    finger_samples.append(pair[0])
                    linear_samples.append(pair[1])
                name = nodes[i % node_count].name
                try:
                    client = DhtClient([source.self_ref])
                    tick = time.perf_counter()
                    resolved = await client.lookup(name)
                    elapsed = (time.perf_counter() - tick) * 1000
                    if resolved["record"] != expected_records[name]:
                        raise AssertionError(
                            f"resolve returned incorrect record for {name}"
                        )
                    if not _same_identity(
                        NodeRef.from_dict(resolved["owner"]),
                        successor_for(hash_id(f"service:{name}", bits), refs, bits),
                    ):
                        raise AssertionError("resolve returned incorrect owner")
                    if resolved["record_reads"] > min(3, node_count):
                        raise AssertionError("lookup exceeded replication bound")
                    resolve_samples.append(
                        (
                            elapsed,
                            resolved["hops"],
                            resolved["rpc_count"],
                            resolved["record_reads"],
                        )
                    )
                except (OSError, asyncio.TimeoutError, RemoteError):
                    failures["resolve"] += 1
                if (i + 1) % 250 == 0 or i + 1 == queries:
                    notify(
                        f"nodes={node_count} measured {i + 1}/{queries} queries per branch"
                    )
            return {
                "nodes": node_count,
                "queries": queries,
                "mode": mode,
                "convergence_seconds": convergence_seconds,
                "maintenance_paused": True,
                "errors": sum(failures.values()),
                "errors_by_branch": failures,
                "error_rate": sum(failures.values()) / (queries * 3),
                "finger": summary(finger_samples),
                "successor_baseline": summary(linear_samples),
                "resolve": summary(resolve_samples),
            }
        finally:
            for node in reversed(nodes):
                await node.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, nargs="+", default=[4, 8, 16, 32])
    parser.add_argument("--queries", type=int, default=1000)
    parser.add_argument("--bits", type=int, default=32)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--mode", choices=["natural", "snapshot"], default="natural")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("runs must be positive")
    results = []
    for run_index in range(1, args.runs + 1):
        for count in args.nodes:
            result = {
                "run": run_index,
                **asyncio.run(run(count, args.queries, args.bits, args.mode)),
            }
            results.append(result)
            print(
                f"run={run_index} nodes={count} errors={result['errors']}",
                file=sys.stderr,
                flush=True,
            )
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
    if any(result["errors"] for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
