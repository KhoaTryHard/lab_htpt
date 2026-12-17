"""Kịch bản nghiệm thu: mọi điều kiện được kiểm tra từ phản hồi TCP thật."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from .harness import PROJECT_ROOT, Cluster, require
from .model import REPLICAS


def successful(result: dict) -> dict:
    require(result.get("ok"), str(result))
    return result


def write(cluster: Cluster, key: str, value: str, **fields) -> dict:
    return successful(cluster.call("PROXY", "PUT", key=key, value=value, **fields))


def sync(cluster: Cluster, source: str, peer: str) -> dict:
    return successful(cluster.call(source, "GOSSIP", peer=peer))


def slide38(cluster: Cluster) -> dict:
    result = write(cluster, "user1", "Bob", targets=["S1", "S2", "S3"])
    require(
        result["acknowledgements"] == 3 and result["record"]["version_number"] == 1,
        "write v1",
    )
    require(
        all("user1" not in cluster.store(n) for n in ("S4", "S5")),
        "S4/S5 must still be stale",
    )
    exchange = sync(cluster, "S3", "S4")
    require(cluster.store("S4")["user1"] == result["record"], "S4 must receive Bob v1")
    deleted = successful(
        cluster.call("PROXY", "DELETE", key="user1", targets=["S1", "S2", "S3"])
    )
    require(
        deleted["record"] == {"value": None, "version_number": 2, "is_tombstone": True},
        "delete v2",
    )
    for node in ("S4", "S5"):
        sync(cluster, "S3", node)
    require(
        all(cluster.store(n)["user1"] == deleted["record"] for n in REPLICAS),
        "all tombstones",
    )
    return {
        "write": result,
        "stale_before_sync": ["S4", "S5"],
        "sync": exchange,
        "delete": deleted,
        "converged": list(REPLICAS),
    }


def push_pull(cluster: Cluster) -> dict:
    for i in range(7):
        write(cluster, f"left{i}", f"L{i}", targets=["S1", "S2", "S3"])
        write(cluster, f"right{i}", f"R{i}", targets=["S3", "S4", "S5"])
    result = sync(cluster, "S1", "S5")
    require(
        len(result["pulled"]) == 7 and len(result["pushed"]) == 7,
        "two directions, seven keys",
    )
    require(
        cluster.store("S1") == cluster.store("S5"), "two stores converge in one round"
    )
    return result


def tombstone(cluster: Cluster) -> dict:
    old = write(cluster, "deleted", "old", targets=["S1", "S2", "S3"])
    sync(cluster, "S1", "S5")
    cluster.control("S5", blocked=["S1", "S2", "S3", "S4"])
    deleted = successful(
        cluster.call("PROXY", "DELETE", key="deleted", targets=["S1", "S2", "S3"])
    )
    require(
        cluster.store("S5")["deleted"] == old["record"],
        "isolated node keeps old record",
    )
    cluster.control("S5", blocked=[])
    sync(cluster, "S5", "S1")
    sync(cluster, "S5", "S4")
    require(
        all(cluster.store(n)["deleted"] == deleted["record"] for n in REPLICAS),
        "no resurrection",
    )
    read = successful(cluster.call("PROXY", "GET", key="deleted"))
    require(
        not read["found"] and read["record"]["is_tombstone"],
        "quorum must return deletion",
    )
    return {"old": old, "delete": deleted, "read": read}


def availability(cluster: Cluster) -> dict:
    for node in ("S4", "S5"):
        cluster.stop(node, crash=True)
    result = write(cluster, "available", "three-alive")
    read = successful(cluster.call("PROXY", "GET", key="available"))
    cluster.stop("S3", crash=True)
    failed_write = cluster.call("PROXY", "PUT", key="available", value="no-quorum")
    failed_read = cluster.call("PROXY", "GET", key="available")
    for response in (failed_write, failed_read):
        require(
            not response["ok"] and response["error"]["code"] == "QUORUM_UNAVAILABLE",
            "three failures",
        )
    require(
        all(cluster.store(n)["available"] == result["record"] for n in ("S1", "S2")),
        "failed vote must not apply",
    )
    return {
        "two_failures": {"write": result, "read": read},
        "three_failures": {"write": failed_write, "read": failed_read},
    }


def rowa(cluster: Cluster) -> dict:
    result = write(cluster, "rowa", "all-five")
    require(result["acknowledgements"] == 5, "ROWA requires five ACKs")
    cluster.stop("S5", crash=True)
    failed = cluster.call("PROXY", "PUT", key="rowa", value="unavailable")
    require(
        not failed["ok"] and failed["error"]["code"] == "QUORUM_UNAVAILABLE",
        "all writes need all nodes",
    )
    read = successful(cluster.call("PROXY", "GET", key="rowa", targets=["S1"]))
    require(read["value"] == "all-five", "single replica read")
    return {"write": result, "failed": failed, "read": read}


def background(cluster: Cluster) -> dict:
    result = write(cluster, "background", "automatic", targets=["S1", "S2", "S3"])
    cluster.wait(
        lambda: all(
            cluster.store(n).get("background") == result["record"] for n in REPLICAS
        ),
        "automatic gossip convergence",
        timeout=20,
    )
    deleted = successful(
        cluster.call("PROXY", "DELETE", key="background", targets=["S1", "S2", "S3"])
    )
    cluster.wait(
        lambda: all(
            cluster.store(n).get("background") == deleted["record"] for n in REPLICAS
        ),
        "automatic tombstone convergence",
        timeout=20,
    )
    ticks = {
        n: [e for e in cluster.events(n) if e["event"] == "gossip_tick"]
        for n in REPLICAS
    }
    require(all(ticks.values()), "every replica must run a background thread")
    require(
        all(
            e["peer"] != n and e["interval"] == 2.0
            for n, events in ticks.items()
            for e in events
        ),
        "2-second random peer ticks",
    )
    return {
        "write": result,
        "delete": deleted,
        "ticks": {n: len(events) for n, events in ticks.items()},
    }


def retry_order(cluster: Cluster) -> dict:
    first = write(cluster, "retry", "first", request_id="repeat")
    repeat = write(cluster, "retry", "first", request_id="repeat")
    require(
        repeat["record"] == first["record"] and repeat["replayed"], "idempotent retry"
    )
    conflict = cluster.call(
        "PROXY", "PUT", key="retry", value="changed", request_id="repeat"
    )
    require(
        not conflict["ok"] and conflict["error"]["code"] == "REQUEST_CONFLICT",
        "conflicting retry",
    )
    with ThreadPoolExecutor(max_workers=6) as pool:
        concurrent = list(
            pool.map(lambda i: write(cluster, "concurrent", str(i)), range(6))
        )
    versions = [r["record"]["version_number"] for r in concurrent]
    require(len(set(versions)) == 6, "unique concurrent versions")
    read = successful(cluster.call("PROXY", "GET", key="concurrent"))
    require(
        read["record"]
        == max(concurrent, key=lambda r: r["record"]["version_number"])["record"],
        "highest version",
    )
    return {
        "first": first,
        "repeat": repeat,
        "conflict": conflict,
        "concurrent": concurrent,
    }


def uncertain_write(cluster: Cluster) -> dict:
    targets = ["S1", "S2", "S3"]
    cluster.control("S3", ack_delay=1.0)
    timed_out = cluster.call(
        "PROXY",
        "PUT",
        key="uncertain",
        value="applied",
        targets=targets,
        request_id="uncertain-id",
    )
    require(
        not timed_out["ok"] and timed_out["error"]["code"] == "WRITE_UNCERTAIN",
        "uncertain result",
    )
    require(
        all(cluster.store(n).get("uncertain") == timed_out["record"] for n in targets),
        "ACK timeout after merge",
    )
    cluster.control("S3", ack_delay=0)
    retry = write(
        cluster, "uncertain", "applied", targets=targets, request_id="uncertain-id"
    )
    require(retry["record"] == timed_out["record"], "retry keeps version and targets")
    return {"timeout": timed_out, "retry": retry}


SCENARIOS = {
    "slide38": slide38,
    "push-pull": push_pull,
    "tombstone": tombstone,
    "availability": availability,
    "rowa": rowa,
    "background": background,
    "retry-order": retry_order,
    "uncertain-write": uncertain_write,
}
OPTIONS = {
    "rowa": {"nr": 1, "nw": 5},
    "push-pull": {"batch_size": 2},
    "background": {"gossip": True},
}
TITLES = {
    "slide38": "Trace slide 38: Bob, replica cu va tombstone",
    "push-pull": "Push-Pull: dong bo du lieu theo ca hai chieu",
    "availability": "Quorum 3/3: hai node dung van hoat dong",
    "tombstone": "Node cu noi lai: du lieu da xoa khong hoi sinh",
    "rowa": "Read One Write All: NR=1, NW=5",
    "background": "Gossip nen ngau nhien moi 2 giay",
    "retry-order": "Retry va ghi dong thoi giu thu tu version",
    "uncertain-write": "Timeout ACK sau khi du lieu da duoc ghi",
}


def present(name: str, evidence: dict) -> None:
    if name == "slide38":
        result = evidence["write"]
        print(
            f"[CLIENT] Write key='user1' val='{result['record']['value']}' (NW={result['nw']})"
        )
        print(
            " | ".join(
                f"[{n}] Write ACK Ver {result['record']['version_number']}"
                for n in result["replicas"]
            )
        )
        print(
            f"[SYSTEM] Write Committed. {', '.join(evidence['stale_before_sync'])} are stale (Ver 0)."
        )
        print(
            f"[GOSSIP] S3 initiates Push-Pull with {evidence['sync']['peer']}; pushed={evidence['sync']['pushed']}"
        )
        print(
            f"[CLIENT] Delete key='user1' -> Tombstone (Ver {evidence['delete']['record']['version_number']})"
        )
        print(f"[SYSTEM] Tombstone converged: {', '.join(evidence['converged'])}")
    elif name == "push-pull":
        print(
            f"[GOSSIP] pushed={len(evidence['pushed'])}, pulled={len(evidence['pulled'])}; batch=2"
        )
    elif name == "availability":
        print(
            f"[SYSTEM] 2 crashes: write ACK={evidence['two_failures']['write']['acknowledgements']}, read OK"
        )
        print(
            f"[SYSTEM] 3 crashes: {evidence['three_failures']['write']['error']['code']}"
        )
    else:
        print(
            "[SYSTEM] Da kiem chung trang thai va phan hoi TCP; xem summary.json de doi chieu."
        )


def run_demo(
    scenario: str = "lab", output: Path | None = None, quiet: bool = False
) -> dict:
    names = (
        list(SCENARIOS)
        if scenario == "all"
        else ["slide38", "push-pull", "availability"]
        if scenario == "lab"
        else [scenario]
    )
    directory = (
        Path(output).resolve()
        if output
        else PROJECT_ROOT
        / "runs"
        / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    )
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("output directory must be new or empty")
    directory.mkdir(parents=True, exist_ok=True)
    results = []
    for index, name in enumerate(names, 1):
        if not quiet:
            print(f"\n=== {index}. {TITLES[name]} ===", flush=True)
        cluster = Cluster(directory / name, **OPTIONS.get(name, {}))
        try:
            with cluster:
                evidence = SCENARIOS[name](cluster)
            result = {"scenario": name, "passed": True, "evidence": evidence}
            if not quiet:
                present(name, evidence)
        except (AssertionError, ValueError, OSError, RuntimeError) as exc:
            result = {"scenario": name, "passed": False, "error": str(exc)}
        result["cleanup_verified"] = cluster.cleanup_verified
        result["passed"] = result["passed"] and cluster.cleanup_verified
        results.append(result)
        if not quiet:
            print(
                f"[{'PASS' if result['passed'] else 'FAIL'}] {name}; cleanup={cluster.cleanup_verified}",
                flush=True,
            )
    summary = {
        "passed": all(r["passed"] for r in results),
        "scenarios": results,
        "output": str(directory),
    }
    (directory / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    if not quiet:
        print(
            f"\nKet qua: {sum(r['passed'] for r in results)}/{len(results)} PASS | Log: {directory}"
        )
    return summary
