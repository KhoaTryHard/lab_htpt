"""Kịch bản dựa trên RPC thật; mỗi PASS có assertion và bằng chứng JSON."""

import asyncio
import json
import uuid
from datetime import datetime
from pathlib import Path

from .harness import Cluster, require
from .model import dominates, vector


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
    trace = [
        "[CLIENT] Write W1 (Profile Name = 'Alice') -> Sent to Server S1",
        f"[S1] Write ACK | Client V_write updated to {tuple(ack['V_write'])}",
        f"[SYSTEM] Routing Client Read R1 to Server S2... S2 Clock = {tuple(stale['vector'])}",
        "[PROXY] Validation Failed! S2 does not dominate Client V_write (1, 0, 0)",
        "[PROXY] Fetching missing Write Set W1 from S1 -> Applying to S2...",
        f"[S2] State Updated to {tuple(reply['vector'])} | Read R1 Executed -> Returns {reply['record']['value']!r}",
        "[CLIENT] Read-Your-Writes Guarantee Preserved!",
    ]
    return {
        "write": ack,
        "stale_vector": stale["vector"],
        "read": reply,
        "console_trace": trace,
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
    return {
        "first": first,
        "unprotected_read": baseline,
        "protected_read": protected,
        "console_trace": [
            "[MR] S1 -> reader: Alice v2; V_read = (2, 0, 0)",
            "[BASELINE none] S2 -> Alice v1 (du lieu cu)",
            "[PROXY] S2 (1,0,0) < V_read (2,0,0): fetch W2",
            "[MR] S2 -> reader: Alice v2; bao dam khong doc lui",
        ],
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
    write(cluster)
    operation_id = uuid.uuid4().hex

    async def exercise() -> dict:
        task = asyncio.create_task(
            cluster.acall(
                "PROXY",
                "READ",
                session="client",
                server="S2",
                key="profile_name",
                recovery="wait",
                request_id=operation_id,
            )
        )
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 1
        try:
            while not any(
                e["event"] == "session_stall" and e["request_id"] == operation_id
                for e in cluster.events("PROXY")
            ):
                require(loop.time() < deadline, "No actual session stall observed")
                await asyncio.sleep(0.01)
            require(not task.done(), "Read returned before replication")
            before = await cluster.acall("S2", "STATUS")
            require(before["vector"] == [0, 0, 0], "S2 is not stale during wait")
            replicated = await cluster.acall("S2", "REPLICATE")
            reply = await task
            require(reply["ok"], f"Wait recovery failed: {reply}")
            expect_value(reply, "Alice")
            require(not reply["fetched"], "Wait recovery must not perform proxy fetch")
            return {
                "read": reply,
                "checked_stall_before_replication": True,
                "replicated": replicated,
                "console_trace": [
                    "[WAIT] S2 (0,0,0): read dang cho, chua tra du lieu",
                    "[SYSTEM] Cho phep replication W1 tu S1 sang S2",
                    "[S2] (1,0,0): tra Alice sau khi du session history",
                ],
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


def run_demo(
    scenario: str = "lab", output_dir: Path | None = None, quiet: bool = False
) -> dict:
    selected = (
        LAB_SCENARIOS
        if scenario == "lab"
        else tuple(SCENARIOS)
        if scenario == "all"
        else (scenario,)
    )
    directory = Path(
        output_dir
        or Path("runs") / f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}"
    ).resolve()
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("output-dir must be new or empty; old evidence is preserved")
    directory.mkdir(parents=True, exist_ok=True)
    summary = {"passed": True, "output_dir": str(directory), "scenarios": {}}
    for name in selected:
        cluster = Cluster(
            directory / name,
            replication=name == "background-replication",
            replication_delay=1.0 if name == "background-replication" else 0.3,
        )
        try:
            with cluster:
                evidence = SCENARIOS[name](cluster)
            result = {
                "passed": True,
                "cleanup_verified": cluster.cleanup_verified,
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
            result = {
                "passed": False,
                "cleanup_verified": cluster.cleanup_verified,
                "error": str(exc),
                "diagnostics": cluster.diagnostics(),
            }
            summary["passed"] = False
        summary["scenarios"][name] = result
        if not quiet:
            print(f"\n=== {name} ===", flush=True)
            for line in result.get("evidence", {}).get("console_trace", []):
                print(line, flush=True)
            print(
                f"{'PASS' if result['passed'] else 'FAIL'} | cleanup={result['cleanup_verified']}",
                flush=True,
            )
            if not result["passed"]:
                print(result["error"], flush=True)
    (directory / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if not quiet:
        print(
            f"\nKet qua: {'PASS' if summary['passed'] else 'FAIL'} | {len(selected)} kich ban"
        )
        print(f"Bang chung: {directory}")
    return summary
