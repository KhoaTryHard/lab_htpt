"""Console demo. Các dòng kết quả được lấy từ store sau mỗi thao tác."""

import argparse
import sys
from .model import Policy, Store, Unavailable


def nodes(ids):
    return ",".join(f"S{i}" for i in ids)


def check(condition):
    if not condition:
        raise RuntimeError("Kết quả khác dự kiến")


def show(policy):
    print(
        f"N={policy.n} NR={policy.nr} NW={policy.nw} | "
        f"NR+NW={policy.nr + policy.nw}>{policy.n} | 2*NW={2 * policy.nw}>{policy.n}"
    )


def write(db, value):
    record, voters = db.put("name", value)
    print(f"PUT name={value} v{record.version} | ACK {nodes(voters)}")
    return record


def read(db, expected):
    record, votes = db.get("name", reversed(db.replicas))
    trace = " ".join(f"S{i}=v{r.version}" if r else f"S{i}=∅" for i, r in votes.items())
    print(f"GET name | {trace} -> {record}")
    check(record == expected)


def policy_demo(p):
    show(p)
    db = Store(p)
    read(db, write(db, "Alice"))
    print(f"Chịu lỗi tối đa khi đọc: {p.n - p.nr}, khi ghi: {p.n - p.nw}")


def failure_demo(count):
    db = Store(Policy(5, 3, 3))
    show(db.policy)
    first = write(db, "Alice")
    db.crash(*range(1, count + 1))
    print(f"CRASH {nodes(sorted(db.down))}")
    if count == 2:
        newest = write(db, "Bob")
        read(db, newest)
        for i in (1, 2):
            sources = db.recover(i)
            check(db.replicas[i]["name"] == newest)
            print(f"REPAIR S{i} từ {nodes(sources)} -> v{newest.version}")
        read(db, newest)
    else:
        for op, call in [
            ("PUT", lambda: write(db, "Bob")),
            ("GET", lambda: db.get("name")),
        ]:
            try:
                call()
            except Unavailable as exc:
                print(f"{op} bị từ chối | {exc}")
            else:
                raise RuntimeError(f"{op} thiếu quorum nhưng vẫn thành công")
        check(db.version == first.version)
        db.restart(3)
        print("RESTART S3 với dữ liệu cũ")
        read(db, first)


def reject(nr, nw):
    try:
        Policy(5, nr, nw)
    except ValueError as exc:
        print(f"N=5 NR={nr} NW={nw} | Từ chối đúng | {exc}")
        return
    raise RuntimeError("Cấu hình sai được chấp nhận")


SCENARIOS = {
    "read-heavy": lambda: policy_demo(Policy(5, 1, 5)),
    "balanced": lambda: policy_demo(Policy(5, 3, 3)),
    "write-heavy": lambda: policy_demo(Policy(5, 5, 3)),
    "no-overlap": lambda: reject(2, 3),
    "no-majority": lambda: reject(4, 2),
    "two-down": lambda: failure_demo(2),
    "three-down": lambda: failure_demo(3),
}


def main():
    parser = argparse.ArgumentParser(description="Gifford quorum KV")
    sub = parser.add_subparsers(dest="command")
    demo = sub.add_parser("demo")
    demo.add_argument("--scenario", choices=["all", *SCENARIOS], default="all")
    for name in ("validate", "simulate"):
        command = sub.add_parser(name)
        for flag in ("--n", "--nr", "--nw"):
            command.add_argument(flag, required=True, type=int)
    args = parser.parse_args()
    if args.command in ("validate", "simulate"):
        try:
            p = Policy(args.n, args.nr, args.nw)
        except ValueError as exc:
            parser.error(str(exc))
        if args.command == "simulate":
            policy_demo(p)
        else:
            show(p)
        return
    chosen = getattr(args, "scenario", "all")
    completed = []
    for name, scenario in SCENARIOS.items():
        if chosen in ("all", name):
            print(f"\n[{name}]")
            scenario()
            completed.append(name)
    print("\nKịch bản        | Kết quả")
    for name in completed:
        print(f"{name:15} | PASS")
    print(f"PASS {len(completed)}/{len(completed)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
