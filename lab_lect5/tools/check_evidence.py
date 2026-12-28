"""Đối chiếu 12 WAL và trace với kết quả TCP, không ghi vào WAL mẫu."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from twopc.harness import LAB_SCENARIOS, SCENARIOS  # noqa: E402
from twopc.state import replay_coordinator, replay_participant  # noqa: E402


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def check():
    root = ROOT / "evidence"
    report = json.loads((root / "results.json").read_text(encoding="utf8"))
    require([s["scenario"] for s in report["results"]] == list(SCENARIOS), "scenarios")
    for result in report["results"]:
        name = result["scenario"]
        require(result["passed"] and result["completed"], name)
        if name not in LAB_SCENARIOS:
            continue
        folder = root / name
        trace = (folder / "trace.txt").read_text(encoding="utf8")
        decision = "GLOBAL_COMMIT" if name == "all-commit" else "GLOBAL_ABORT"
        (tx,) = result["transactions"]
        require(tx["decision"] == result["decision"] == decision, name)
        require(tx["acked"] == ["P1", "P2", "P3"] and tx["wal_ended"], name)
        for i, node in enumerate(("COORD", "P1", "P2", "P3")):
            path = folder / "data" / node / "wal.jsonl"
            raw = path.read_bytes()
            records = [json.loads(s) for s in raw.splitlines()]
            require(raw.endswith(b"\n") and records[0]["event"] == "META", path)
            require(records[0]["data"]["node"] == node, path)
            require(all(r["seq"] == j for j, r in enumerate(records, 1)), path)
            if not i:
                coord = replay_coordinator(records[1:])["101"]
                require(coord.done and coord.decision == decision, path)
                continue
            states, store, locks = replay_participant(records[1:], {"x": 0})
            require(
                states["101"].decision == decision
                and not locks
                and not tx["locks"][node],
                path,
            )
            require(
                store["x"]
                == tx["values"][node]
                == (10 * i if name == "all-commit" else 0),
                path,
            )
            require(
                trace.index(f"[{node}] Tx 101 Log {decision}")
                < trace.index(f"[COORD] Tx 101 Nhan ACK tu {node}")
                < trace.index("[COORD] Tx 101 Log END_2PC"),
                path,
            )
        print(name, decision, tx["values"], "PASS")


if __name__ == "__main__":
    check()
