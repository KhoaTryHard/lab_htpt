"""Ba phần trình bày dùng chung một cụm; mỗi dòng xuất sau kiểm chứng TCP."""

from pathlib import Path

from .harness import Cluster, require
from .model import NODES, REPLICAS
from .scenarios import Emitter, background, slide38, sync, write


def bidirectional(cluster: Cluster, emit: Emitter) -> dict:
    left = write(cluster, "left", "L", targets=["S1", "S2", "S3"])
    right = write(cluster, "right", "R", targets=["S3", "S4", "S5"])
    before = {
        n: {k: v for k, v in cluster.store(n).items() if k in ("left", "right")}
        for n in ("S1", "S5")
    }
    require(before["S1"] == {"left": left["record"]}, "S1 only has left")
    require(before["S5"] == {"right": right["record"]}, "S5 only has right")
    emit("[BEFORE] S1: left=L, thieu right | S5: right=R, thieu left")
    exchange = sync(cluster, "S1", "S5")
    require(
        exchange["pushed"] == ["left"] and exchange["pulled"] == ["right"],
        "one push and one pull in the same round",
    )
    after = {
        n: {k: v for k, v in cluster.store(n).items() if k in ("left", "right")}
        for n in ("S1", "S5")
    }
    expected = {"left": left["record"], "right": right["record"]}
    require(
        all(store == expected for store in after.values()), "both nodes have both keys"
    )
    emit(
        f"[GOSSIP] S1->S5 push={exchange['pushed']} | S1<-S5 pull={exchange['pulled']}"
    )
    emit("[AFTER] S1 va S5 cung co left=L, right=R sau mot luot Push-Pull.")
    return {"before": before, "exchange": exchange, "after": after}


def automatic(cluster: Cluster, emit: Emitter) -> dict:
    for node in REPLICAS:
        cluster.control(node, gossip=True)
    states = {n: cluster.call(n, "STATUS") for n in REPLICAS}
    require(
        all(s["gossip"] and s["gossip_interval"] == 2.0 for s in states.values()),
        "enable gossip at 2 seconds on every replica",
    )
    emit("[GOSSIP] Bat thread nen tai S1..S5: chu ky 2s, chon peer ngau nhien.")
    return background(cluster, emit)


PARTS = (
    ("slide38", "Quorum va trace slide 38", slide38),
    ("push-pull", "Push-Pull hai chieu", bidirectional),
    ("background", "Gossip nen moi 2 giay", automatic),
)


def run_presentation(directory: Path, emit: Emitter) -> dict:
    emit("LAB 8 | Gossip & Quorum Simulator | Slide 36-38")
    emit("[SYSTEM] Dang khoi dong PROXY va 5 replica TCP...")
    cluster = Cluster(directory / "cluster")
    results = []
    current = "startup"
    startup = {}
    try:
        with cluster:
            require(
                set(cluster.ready_nodes) == set(NODES), "six nodes must answer PING"
            )
            startup = {
                "process_ids": {n: p.pid for n, p in cluster.processes.items()},
                "ready_nodes": list(cluster.ready_nodes),
            }
            require(
                len(set(startup["process_ids"].values())) == 6, "six distinct processes"
            )
            nr, nw = cluster.config.nr, cluster.config.nw
            emit(
                f"[SYSTEM] San sang: PROXY + S1..S5 (6 tien trinh); N=5, NR={nr}, NW={nw}"
            )
            emit(f"[QUORUM] NR+NW={nr + nw}>5; 2*NW={2 * nw}>5 -> hop le.")
            emit("[SYSTEM] Gossip nen tam tat de quan sat replica cu o phan 1-2.")
            for index, (name, title, execute) in enumerate(PARTS, 1):
                current = name
                emit(f"\n=== {index}. {title} ===")
                evidence = execute(cluster, emit)
                results.append({"scenario": name, "passed": True, "evidence": evidence})
                emit(f"[PASS] {title}")
            current = "cleanup"
    except (AssertionError, ValueError, OSError, RuntimeError) as exc:
        results.append({"scenario": current, "passed": False, "error": str(exc)})
        emit(f"[FAIL] {current}: {exc}")
    passed = (
        len(results) == len(PARTS)
        and all(r["passed"] for r in results)
        and cluster.cleanup_verified
    )
    summary = {
        "passed": passed,
        "scenarios": results,
        "output": str(directory),
        "cluster_count": 1,
        "startup": startup,
        "cleanup_verified": cluster.cleanup_verified,
    }
    emit(
        f"\n[KET QUA] {'DAT' if passed else 'CHUA DAT'}: {sum(r['passed'] for r in results)}/{len(PARTS)} phan."
    )
    emit(
        "[SYSTEM] Da dong 6 tien trinh va giai phong cac cong TCP."
        if cluster.cleanup_verified
        else "[SYSTEM] Chua xac minh duoc viec dong cum."
    )
    return summary


def console(line: str) -> None:
    print(line, flush=True)


def present_scenario(name: str, evidence: dict, emit: Emitter) -> None:
    if name == "push-pull":
        emit(
            f"[GOSSIP] pushed={len(evidence['pushed'])}, pulled={len(evidence['pulled'])}; batch=2"
        )
    elif name == "availability":
        emit(
            f"[SYSTEM] 2 crashes: write ACK={evidence['two_failures']['write']['acknowledgements']}, read OK"
        )
        emit(
            f"[SYSTEM] 3 crashes: {evidence['three_failures']['write']['error']['code']}"
        )
    else:
        emit(
            "[SYSTEM] Da kiem chung trang thai va phan hoi TCP; xem summary.json de doi chieu."
        )
