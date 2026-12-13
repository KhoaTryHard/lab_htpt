"""Kiem tra su hoi tu cua topology cho CLI, demo va benchmark."""

from __future__ import annotations

import asyncio
import math
import time
from typing import Any

from .chord import NodeRef, successor_for
from .client import DhtClient


def topology_snapshot(statuses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Chi lay trang thai dinh tuyen de so sanh topology giua hai lan kiem tra."""
    fields = ("name", "node_id", "endpoint", "predecessor", "successor", "fingers")
    return [
        {key: status.get(key) for key in fields}
        for status in sorted(statuses, key=lambda status: status["name"])
    ]


def topology_errors(statuses: list[dict[str, Any]]) -> list[str]:
    if not statuses:
        return ["no nodes responded"]
    errors: list[str] = []
    try:
        bits = int(statuses[0]["bits"])
        if not 1 <= bits <= 32:
            return ["unsupported identifier space"]
        refs = [
            NodeRef(
                s["name"],
                int(s["node_id"]),
                s["endpoint"]["host"],
                int(s["endpoint"]["port"]),
                int(s.get("revision", 0)),
            )
            for s in statuses
        ]
        if len({r.name for r in refs}) != len(refs) or len(
            {r.node_id for r in refs}
        ) != len(refs):
            return ["duplicate node name or identifier"]
        ordered = sorted(refs, key=lambda ref: ref.node_id)

        def matches(value: Any, expected: NodeRef) -> bool:
            return isinstance(value, dict) and (
                value.get("name"),
                value.get("node_id"),
                value.get("host"),
                value.get("port"),
            ) == (expected.name, expected.node_id, expected.host, expected.port)

        for status, ref in zip(statuses, refs, strict=True):
            name = ref.name
            if int(status["bits"]) != bits:
                errors.append(f"{name}: identifier space differs")
                continue
            if not status.get("ready", False):
                errors.append(f"{name}: starting")
            index = ordered.index(ref)
            if not matches(status.get("successor"), ordered[(index + 1) % len(refs)]):
                errors.append(f"{name}: incorrect successor")
            predecessor = status.get("predecessor")
            if not (len(refs) == 1 and predecessor is None) and not matches(
                predecessor, ordered[(index - 1) % len(refs)]
            ):
                errors.append(f"{name}: incorrect predecessor")
            fingers = status.get("fingers", [])
            if len(fingers) != bits:
                errors.append(f"{name}: expected {bits} fingers")
                continue
            for i, finger in enumerate(fingers):
                start = (ref.node_id + (1 << i)) % (1 << bits)
                if finger.get("start") != start or not matches(
                    finger.get("node"), successor_for(start, refs, bits)
                ):
                    errors.append(f"{name}: incorrect finger {i}")
                    break
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        errors.append(f"invalid node status: {exc}")
    return errors


async def wait_for_nodes(
    seeds: list[NodeRef], timeout: float = 60, stable_rounds: int = 2
) -> None:
    if not seeds or not math.isfinite(timeout) or timeout <= 0 or stable_rounds < 1:
        raise ValueError(
            "seeds, positive finite timeout and stable_rounds >= 1 are required"
        )
    client = DhtClient(seeds)
    deadline = time.monotonic() + timeout
    consecutive = 0
    previous = None
    errors = ["nodes not ready"]

    async def status(seed: NodeRef) -> dict[str, Any]:
        return await client.rpc(
            seed,
            {"op": "STATUS"},
            timeout=min(1, max(0.001, deadline - time.monotonic())),
        )

    try:
        while time.monotonic() < deadline:
            results = await asyncio.gather(
                *(status(seed) for seed in seeds), return_exceptions=True
            )
            errors = [
                f"{seed.name}: {result}"
                for seed, result in zip(seeds, results, strict=True)
                if isinstance(result, BaseException)
            ]
            statuses = [result for result in results if isinstance(result, dict)]
            errors.extend(topology_errors(statuses))
            signature = topology_snapshot(statuses)
            if errors:
                consecutive = 0
            else:
                consecutive = consecutive + 1 if previous == signature else 1
                if consecutive >= stable_rounds:
                    return
            previous = signature
            await asyncio.sleep(min(0.5, max(0, deadline - time.monotonic())))
    finally:
        await client.stop()
    raise TimeoutError(
        f"ring did not converge within {timeout:g}s: {'; '.join(errors[:8])}"
    )
