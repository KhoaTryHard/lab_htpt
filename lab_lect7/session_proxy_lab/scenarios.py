"""Kịch bản dựa trên RPC thật; mỗi PASS có assertion và bằng chứng JSON."""

import asyncio
import json
import uuid
from datetime import datetime
from pathlib import Path

from .config import NODES
from .harness import Cluster, require
from .model import dominates, vector
from .presentation import PARTS, trace_lines


def setup(cluster: Cluster, name: str = "client", mode: str = "both") -> dict:
    reply = cluster.call("PROXY", "SESSION", session=name, guarantees=mode)
    require(reply["ok"], f"Session failed: {reply}")
    return reply


def write(
    cluster: Cluster,
    server: str = "S1",
    key: str = "profile_name",
    value="Alice",
    session: str = "client",
    **fields,
) -> dict:
    reply = cluster.call(
        "PROXY", "WRITE", session=session, server=server, key=key, value=value, **fields
    )
    require(reply["ok"], f"Write failed: {reply}")
    return reply


def read(
    cluster: Cluster,
    server: str = "S2",
    key: str = "profile_name",
    session: str = "client",
    **fields,
) -> dict:
    reply = cluster.call(
        "PROXY", "READ", session=session, server=server, key=key, **fields
    )
    require(reply["ok"], f"Read failed: {reply}")
    return reply


def expect_value(reply: dict, value) -> None:
    require(
        reply["found"] and reply["record"]["value"] == value,
        f"Expected value {value!r}; got {reply}",
    )
    require(
        dominates(vector(reply["vector"]), vector(reply["required"])),
        "Read returned an insufficient vector",
    )


def slide38(cluster: Cluster) -> dict:
    setup(cluster, mode="ryw")
    ack = write(cluster)
    require(ack["V_write"] == [1, 0, 0], "Incorrect V_write after ACK")
    stale = cluster.call("S2", "STATUS")
    require(stale["vector"] == [0, 0, 0], "S2 must be stale before the read")
    reply = read(cluster)
    expect_value(reply, "Alice")
    require(
        reply["vector_before"] == [0, 0, 0] and reply["vector"] == [1, 0, 0],
        "Expected S2 to advance from (0,0,0) to (1,0,0)",
    )
    require(
        any(f["source"] == "S1" and f["ids"] == [["S1", 1]] for f in reply["fetched"]),
        "Missing actual write-set fetch from S1",
    )
    return {
        "write": ack,
        "stale_vector": stale["vector"],
        "read": reply,
    }


def monotonic_reads(cluster: Cluster) -> dict:
    write(cluster, value="Alice v1", session="writer")
    cluster.call("S2", "REPLICATE")
    write(cluster, value="Alice v2", session="writer")
    setup(cluster, "reader", "mr")
    first = read(cluster, "S1", session="reader")
    setup(cluster, "baseline", "none")
    baseline = read(cluster, session="baseline")
    expect_value(first, "Alice v2")
    expect_value(baseline, "Alice v1")
    protected = read(cluster, session="reader")
    expect_value(protected, "Alice v2")
    require(
        protected["vector_before"] == [1, 0, 0] and protected["required"] == [2, 0, 0],
        "MR must enforce the earlier observed vector",
    )
    require(
        first["V_write"] == [0, 0, 0] and protected["V_write"] == [0, 0, 0],
        "MR reader must be different from writer",
    )
    require(protected["fetched"], "MR must actually fetch missing writes")
    return {
        "first": first,
        "unprotected_read": baseline,
        "protected_read": protected,
    }


def combined(cluster: Cluster) -> dict:
    write(cluster, key="public", value="observed", session="writer")
    observed = read(cluster, "S1", key="public")
    own = write(cluster, "S2", key="private", value="own-write")
    reply = read(cluster, "S3", key="private")
    expect_value(reply, "own-write")
    require(reply["required"] == [1, 1, 0], "both must merge V_read and V_write")
    require(reply["vector"] == [1, 1, 0], "S3 must fetch both histories")
    return {"observed": observed, "own_write": own, "read": reply}


def wait_recovery(cluster: Cluster) -> dict:
    ack = write(cluster)
    operation_id = uuid.uuid4().hex
    hold_seconds = 0.5

    async def exercise() -> dict:
        loop = asyncio.get_running_loop()
        started = loop.time()
        task = asyncio.create_task(
            cluster.acall(
                "PROXY",
                "READ",
                session="client",
                server="S3",
                key="profile_name",
                recovery="wait",
                request_id=operation_id,
            )
        )
        deadline = loop.time() + 1
        try:
            while not any(
                e["event"] == "session_stall" and e["request_id"] == operation_id
                for e in cluster.events("PROXY")
            ):
                require(loop.time() < deadline, "No actual session stall observed")
                await asyncio.sleep(0.01)
            require(not task.done(), "Read returned before replication")
            await asyncio.sleep(hold_seconds)
            require(not task.done(), "Read completed during propagation delay")
            before = await cluster.acall("S3", "STATUS")
            require(before["vector"] == [0, 0, 0], "S3 is not stale during wait")
            blocked_ms = (loop.time() - started) * 1000
            replicated = await cluster.acall("S3", "REPLICATE")
            reply = await task
            waited_ms = (loop.time() - started) * 1000
            require(reply["ok"], f"Wait recovery failed: {reply}")
            expect_value(reply, "Alice")
            require(not reply["fetched"], "Wait recovery must not perform proxy fetch")
            return {
                "write": ack,
                "read": reply,
                "stale_vector": before["vector"],
                "hold_ms": round(hold_seconds * 1000),
                "blocked_ms": blocked_ms,
                "waited_ms": waited_ms,
                "checked_stall_before_replication": True,
                "still_waiting_after_delay": True,
                "replicated": replicated,
            }
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    return asyncio.run(exercise())


def timeout(cluster: Cluster) -> dict:
    write(cluster)
    before = cluster.call("PROXY", "SESSION", session="client")
    reply = cluster.call(
        "PROXY",
        "READ",
        session="client",
        server="S2",
        key="profile_name",
        recovery="wait",
    )
    after = cluster.call("PROXY", "SESSION", session="client")
    require(
        not reply["ok"] and reply["error"]["code"] == "SESSION_NOT_READY",
        "Expected session timeout",
    )
    require(
        before["V_read"] == after["V_read"] and before["V_write"] == after["V_write"],
        "Failed read changed session vectors",
    )
    return {"failed_read": reply, "unchanged_session": after}


def alternate_source(cluster: Cluster) -> dict:
    write(cluster)
    cluster.call("S3", "REPLICATE")
    cluster.stop("S1")
    reply = read(cluster)
    expect_value(reply, "Alice")
    require(
        any(f["source"] == "S3" and f["ids"] for f in reply["fetched"]),
        "Expected S3 to supply S1's write",
    )
    return {"read": reply, "unavailable_origin": "S1"}


def session_isolation(cluster: Cluster) -> dict:
    first = write(cluster, session="owner")
    untouched = setup(cluster, "other")
    require(
        untouched["V_write"] == [0, 0, 0] and untouched["V_read"] == [0, 0, 0],
        "Sessions must not share vectors",
    )
    second = write(cluster, "S2", session="other", value="Bob")
    reply = read(cluster, "S3", session="other")
    expect_value(reply, "Bob")
    cluster.call("S3", "REPLICATE")
    require(
        cluster.call("S3", "STATUS")["records"]["profile_name"]["value"] == "Bob",
        "An older delayed write overwrote a newer write",
    )
    return {
        "first_write": first,
        "untouched_session": untouched,
        "second_write": second,
        "read": reply,
    }


def background_replication(cluster: Cluster) -> dict:
    write(cluster)
    initial = cluster.call("S2", "STATUS")
    require(initial["vector"] == [0, 0, 0], "Expected delayed replication")
    cluster.wait(
        lambda: all(
            cluster.call(n, "STATUS")["vector"] == [1, 0, 0] for n in ("S2", "S3")
        ),
        "background convergence",
    )
    reply = read(cluster, recovery="wait")
    expect_value(reply, "Alice")
    return {
        "initial_stale_vector": initial["vector"],
        "read": reply,
        "background_events": {
            n: [e for e in cluster.events(n) if e["event"] == "background_applied"]
            for n in ("S2", "S3")
        },
    }


SCENARIOS = {
    "slide38": slide38,
    "monotonic-reads": monotonic_reads,
    "combined": combined,
    "wait-recovery": wait_recovery,
    "timeout": timeout,
    "alternate-source": alternate_source,
    "session-isolation": session_isolation,
    "background-replication": background_replication,
}
LAB_SCENARIOS = ("slide38", "monotonic-reads", "wait-recovery")


def _run_scenario(name: str, directory: Path, quiet: bool) -> dict:
    cluster = Cluster(
        directory / name,
        replication=name == "background-replication",
        replication_delay=1.0 if name == "background-replication" else 0.3,
        operation_timeout=3.0 if name == "wait-recovery" else 1.5,
    )
    try:
        with cluster:
            nodes_ready = {node: cluster.call(node, "PING")["ready"] for node in NODES}
            require(all(nodes_ready.values()), "Cluster is not ready")
            if not quiet:
                print(
                    "[SYSTEM] San sang: PROXY + S1/S2/S3 (4 tien trinh TCP).",
                    flush=True,
                )
            evidence = SCENARIOS[name](cluster)
            evidence["console_trace"] = trace_lines(name, evidence)
        return {
            "passed": True,
            "cleanup_verified": cluster.cleanup_verified,
            "nodes_ready": nodes_ready,
            "evidence": evidence,
        }
    except (
        AssertionError,
        RuntimeError,
        OSError,
        TimeoutError,
        ValueError,
        KeyError,
    ) as exc:
        return {
            "passed": False,
            "cleanup_verified": cluster.cleanup_verified,
            "error": str(exc),
            "diagnostics": cluster.diagnostics(),
        }


def _print_summary(summary: dict) -> None:
    print("\nKET QUA", flush=True)
    for name, result in summary["scenarios"].items():
        print(
            f"{'PASS' if result['passed'] else 'FAIL':4} | {PARTS[name][0]}",
            flush=True,
        )
    if all(item["cleanup_verified"] for item in summary["scenarios"].values()):
        print("Da dong cac tien trinh va giai phong cong.", flush=True)
    else:
        print("FAIL - Chua dong duoc toan bo cum; xem chan doan.", flush=True)
    print(f"Bang chung: {summary['output_dir']}")


def run_demo(
    scenario: str = "lab", output_dir: Path | None = None, quiet: bool = False
) -> dict:
    if scenario == "lab":
        selected = LAB_SCENARIOS
    elif scenario == "all":
        selected = tuple(SCENARIOS)
    else:
        selected = (scenario,)
    directory = Path(
        output_dir
        or Path("runs") / f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}"
    ).resolve()
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("output-dir must be new or empty; old evidence is preserved")
    directory.mkdir(parents=True, exist_ok=True)
    summary = {"passed": True, "output_dir": str(directory), "scenarios": {}}
    if not quiet:
        print("LAB 7 - CLIENT-CENTRIC SESSION PROXY", flush=True)
        print("CLIENT -> PROXY -> S1 / S2 / S3 | 4 tien trinh TCP", flush=True)
        print("V_read: lich su da doc | V_write: lich su write da duoc ACK", flush=True)
    for index, name in enumerate(selected, start=1):
        title, conclusion = PARTS[name]
        if not quiet:
            print(f"\n=== PHAN {index}/{len(selected)}: {title} ===", flush=True)
            print(f"Muc tieu: {conclusion}", flush=True)
        result = _run_scenario(name, directory, quiet)
        summary["passed"] = summary["passed"] and result["passed"]
        summary["scenarios"][name] = result
        if not quiet:
            for line in result.get("evidence", {}).get("console_trace", []):
                print(line, flush=True)
            print(
                f"PASS - {conclusion}" if result["passed"] else f"FAIL - {title}",
                flush=True,
            )
            if not result["passed"]:
                print(result["error"], flush=True)
    (directory / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if not quiet:
        _print_summary(summary)
    return summary
