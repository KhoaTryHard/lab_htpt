"""Kịch bản slide 39; mỗi thông báo thành công đi sau kiểm chứng tương ứng."""

import json
import time
import uuid
from datetime import datetime
from pathlib import Path

from .harness import Cluster
from .protocol import LabError, decode_data, encode_data
from .storage import FILE_PATH, INITIAL_DATA, UPDATED_DATA, digest


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def audit_replicas(directory, status):
    """Đọc file trên đĩa độc lập với bộ đếm replica do server trả về."""
    checked = []
    for item in status["files"]:
        for chunk in item["chunks"]:
            nodes = chunk["healthy_nodes"]
            require(
                len(set(nodes)) == 2,
                f"Chunk {chunk['id']} does not have two healthy nodes",
            )
            for node in nodes:
                require(status["nodes"][node], f"{node} is not active")
                path = directory / "storage" / node / f"chunk_{chunk['id']}.bin"
                block = path.read_bytes()
                require(
                    len(block) == chunk["size"] and digest(block) == chunk["sha256"],
                    f"Replica content mismatch: {path}",
                )
                checked.append(
                    {"chunk_id": chunk["id"], "node": node, "sha256": digest(block)}
                )
    return checked


def validate_recovery(chunks, failure):
    expected = {chunk["id"] for chunk in chunks}
    repairs = failure["repairs"]
    repaired = {repair["chunk_id"] for repair in repairs}
    require(
        not failure["under_replicated"]
        and repaired == expected
        and len(repairs) == len(expected),
        "Recovery did not restore every chunk",
    )
    require(
        all(
            repair["restored"]
            and repair["source"] == "DataNode_1"
            and repair["target"] == "DataNode_3"
            for repair in repairs
        ),
        "Recovery locations or verification results are incorrect",
    )


def slide39(cluster, emit):
    cache = cache_scenario(cluster, emit)
    replication = replication_scenario(cluster, emit)
    return {"scenario": "slide39", "passed": True, **cache, **replication}


def cache_scenario(cluster, emit):
    call = cluster.command
    emit("--- 1. File Handle, Close-to-Open và TTL ---")
    lookup = call("CLIENT_1", "LOOKUP", path=FILE_PATH)
    handle = lookup["handle"]
    emit(f"[CLIENT_1] LOOKUP path='{FILE_PATH}' -> Obtained FileHandle {handle}.")
    opened = call("CLIENT_1", "OPEN", path=FILE_PATH)
    old = opened["mtime"]
    emit(f"[CLIENT_1] OPEN -> Fetched Attributes (mtime={old}). Cached locally.")
    third = call("CLIENT_3", "OPEN", path=FILE_PATH)
    require(third["handle"] == handle, "Clients must share the same VFS FileHandle")
    call("CLIENT_3", "CLOSE")
    call("CLIENT_2", "OPEN", path=FILE_PATH)
    call("CLIENT_2", "WRITE", data_b64=encode_data(UPDATED_DATA))
    before_close = call("CLIENT_3", "SERVER_STATUS")
    require(
        before_close["files"][0]["mtime"] == old,
        "Buffered WRITE changed server too early",
    )
    initial_read = call("CLIENT_1", "READ")
    require(
        decode_data(initial_read["data_b64"]) == INITIAL_DATA,
        "Initial content mismatch",
    )
    emit("[CLIENT_2] WRITE buffered locally -> Server file unchanged until CLOSE.")
    closed = call("CLIENT_2", "CLOSE")
    new = closed["mtime"]
    require(closed["flushed"] and new > old, "CLOSE must flush and advance mtime")
    emit("[CLIENT_2] CLOSE -> Dirty buffers flushed; server acknowledged.")
    emit(f"[CLIENT_2] WRITE FileHandle {handle} -> Modified server file (mtime={new}).")
    emit("[SERVER] RPC WRITE acknowledged; all chunks stored with 2x replication.")
    stale = call("CLIENT_1", "READ")
    require(
        not stale["revalidated"] and decode_data(stale["data_b64"]) == INITIAL_DATA,
        "Expected an old cached read within TTL",
    )
    emit("[CLIENT_1] READ -> TTL valid. Cached old version (stale read allowed).")
    third_cache = call("CLIENT_3", "STATUS")["cache"][handle]
    require(
        third_cache["ttl_remaining"] > 0,
        "CLIENT_3 TTL expired before reopen demonstration",
    )
    reopened = call("CLIENT_3", "OPEN", path=FILE_PATH)
    third_read = call("CLIENT_3", "READ")
    require(
        reopened["refetched"]
        and reopened["mtime"] == new
        and decode_data(third_read["data_b64"]) == UPDATED_DATA,
        "OPEN must validate even within TTL",
    )
    call("CLIENT_3", "CLOSE")
    emit(
        "[CLIENT_3] OPEN -> GETATTR despite valid TTL; fetched new version after CLIENT_2 CLOSE."
    )
    remaining = call("CLIENT_1", "STATUS")["cache"][handle]["ttl_remaining"]
    emit(f"[CLIENT_1] Waiting {remaining:.2f}s for the real monotonic TTL to expire...")
    time.sleep(remaining + 0.03)
    fresh = call("CLIENT_1", "READ")
    require(
        fresh["ttl_expired"]
        and fresh["invalidated"]
        and fresh["attrs"]["mtime"] == new
        and decode_data(fresh["data_b64"]) == UPDATED_DATA,
        "TTL invalidation failed",
    )
    emit(
        f"[CLIENT_1] READ -> TTL expired. Re-validated mtime ({new} != {old}). Local cache invalidated!"
    )
    call("CLIENT_1", "CLOSE")
    return {
        "handle": handle,
        "old_mtime": old,
        "new_mtime": new,
        "write_buffered_before_close": True,
        "stale_within_ttl": True,
        "reopen_within_ttl_saw_new": True,
        "ttl_invalidated": True,
    }


def replication_scenario(cluster, emit):
    call = cluster.command
    emit("--- 2. Chunk slicing, 2x replication và phục hồi ---")
    before_failure = call("CLIENT_3", "SERVER_STATUS")
    before_audit = audit_replicas(cluster.directory, before_failure)
    chunks = before_failure["files"][0]["chunks"]
    emit(
        f"[HDFS_MASTER] {len(UPDATED_DATA)} bytes -> {len(chunks)} chunks "
        f"of up to {before_failure['chunk_size']} bytes; DataNode_1 + DataNode_2 (2x verified)."
    )
    failure = call("CLIENT_3", "FAIL_DATANODE", node="DataNode_2")
    after_failure = call("CLIENT_3", "SERVER_STATUS")
    after_audit = audit_replicas(cluster.directory, after_failure)
    validate_recovery(chunks, failure)
    repair = failure["repairs"][0]
    emit(
        f"[HDFS_MASTER] DataNode_2 failed! Re-replicating Chunk {repair['chunk_id']} "
        f"to {repair['target']} (2x restored)."
    )
    emit(
        f"[HDFS_MASTER] Recovered {len(failure['repairs'])}/{len(chunks)} chunks "
        "-> DataNode_1 + DataNode_3 (2x verified)."
    )
    call("CLIENT_3", "CLEAR_CACHE")
    call("CLIENT_3", "OPEN", path=FILE_PATH)
    recovered = call("CLIENT_3", "READ")
    require(
        decode_data(recovered["data_b64"]) == UPDATED_DATA,
        "Read after recovery differs from committed file",
    )
    call("CLIENT_3", "CLOSE")
    emit(
        "[CLIENT_3] Fresh READ after failure -> Full file matches SHA-256; DataNode_1 + DataNode_3."
    )
    for name, status in (
        ("before-failure", before_failure),
        ("after-failure", after_failure),
    ):
        (cluster.directory / f"{name}.json").write_text(
            json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return {
        "file_sha256": digest(UPDATED_DATA),
        "before_audit": before_audit,
        "after_audit": after_audit,
        "recovery": failure,
    }


def extended(cluster, emit):
    emit("--- 3. Kiểm chứng lỗi và giới hạn phục hồi ---")
    checks = []

    def expect(code, op, **fields):
        try:
            cluster.command("CLIENT_3", op, **fields)
        except LabError as exc:
            require(exc.code == code, f"Expected {code}, got {exc.code}")
            checks.append(code)
            emit(f"[CHECK] {op} -> {code} (expected).")
        else:
            raise AssertionError(f"Expected {code}")

    expect("NOT_FOUND", "LOOKUP", path="/missing.txt")
    cluster.command("CLIENT_3", "CLEAR_CACHE")
    cluster.command("CLIENT_3", "OPEN", path=FILE_PATH)
    # Chứng minh TTL hết nhưng mtime giữ nguyên chỉ cần GETATTR, không READ lại.
    state = cluster.command("CLIENT_3", "STATUS")
    remaining = next(iter(state["cache"].values()))["ttl_remaining"]
    time.sleep(remaining + 0.03)
    read = cluster.command("CLIENT_3", "READ")
    counts = cluster.command("CLIENT_3", "STATUS")["rpc_counts"]
    require(
        read["revalidated"]
        and not read["invalidated"]
        and counts["READ"] == state["rpc_counts"]["READ"],
        "Unchanged mtime re-fetched content",
    )
    emit(
        "[CLIENT_3] TTL expired, mtime unchanged -> GETATTR only; cached bytes retained."
    )
    cluster.command("CLIENT_3", "CLOSE")
    degraded = cluster.command("CLIENT_3", "FAIL_DATANODE", node="DataNode_3")
    require(
        degraded["under_replicated"] and not degraded["repairs"],
        "One active node must remain under-replicated",
    )
    emit(
        "[HDFS_MASTER] DataNode_3 failed -> Under-replicated; no healthy destination available."
    )
    cluster.command("CLIENT_3", "CLEAR_CACHE")
    cluster.command("CLIENT_3", "OPEN", path=FILE_PATH)
    cluster.command("CLIENT_3", "WRITE", data_b64=encode_data(b"must not commit"))
    expect("INSUFFICIENT_REPLICAS", "CLOSE")
    state = cluster.command("CLIENT_3", "STATUS")
    require(
        next(iter(state["cache"].values()))["dirty"], "Failed flush lost dirty data"
    )
    return {
        "scenario": "extended",
        "passed": True,
        "expected_errors": checks,
        "unchanged_mtime_kept_cache": True,
        "failed_close_preserved_dirty": True,
    }


def run_demo(output=None, scenario="slide39", quiet=False, verbose=False):
    directory = (
        Path(output)
        if output
        else Path("runs")
        / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    )
    directory = directory.resolve()
    if directory.exists() and (not directory.is_dir() or any(directory.iterdir())):
        raise LabError("OUTPUT_NOT_EMPTY", "Choose a new or empty output directory")
    directory.mkdir(parents=True, exist_ok=True)
    transcript = []

    def emit(line):
        transcript.append(line)
        if not quiet:
            print(line, flush=True)

    cluster = Cluster(directory / "cluster", verbose=verbose)
    # output_dir và đường dẫn trong bản lưu tính từ thư mục chứa summary.json.
    summary = {
        "passed": False,
        "scenario": scenario,
        "output_dir": ".",
        "scenarios": [],
        "process_ids": {},
    }
    try:
        with cluster:
            summary["process_ids"] = {r: p.pid for r, p in cluster.processes.items()}
            require(
                len(set(summary["process_ids"].values())) == 4,
                "Expected four distinct child PIDs",
            )
            emit("LAB 12 - Distributed File System (NFS/HDFS Protocol) Simulator")
            emit(
                "[ARCH] "
                + " | ".join(f"{r} PID={p}" for r, p in summary["process_ids"].items())
            )
            summary["scenarios"].append(slide39(cluster, emit))
            if scenario == "all":
                summary["scenarios"].append(extended(cluster, emit))
        require(
            cluster.cleanup_verified, "Processes or TCP listener were not cleaned up"
        )
        summary["passed"] = True
    except (Exception, KeyboardInterrupt) as exc:
        summary["error"] = {
            "code": getattr(exc, "code", type(exc).__name__),
            "message": str(exc),
        }
        summary["interrupted"] = isinstance(exc, KeyboardInterrupt)
        emit(f"[ERROR] {summary['error']['code']}: {exc}")
    finally:
        summary["cleanup_verified"] = cluster.cleanup_verified
        summary["exit_codes"] = {r: p.poll() for r, p in cluster.processes.items()}
        emit("[KẾT QUẢ] " + ("ĐẠT" if summary["passed"] else "CHƯA ĐẠT"))
        emit(
            "[CLEANUP] "
            + (
                "Server và ba client đã dừng; cổng TCP đã đóng."
                if cluster.cleanup_verified
                else "Không xác minh được cleanup."
            )
        )
        emit(f"[EVIDENCE] {directory / 'summary.json'}")
        saved_lines = [
            "[EVIDENCE] summary.json (relative to this console.txt)"
            if line.startswith("[EVIDENCE]")
            else line
            for line in transcript
        ]
        (directory / "console.txt").write_text(
            "\n".join(saved_lines) + "\n", encoding="utf-8"
        )
        (directory / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if quiet:
        print(json.dumps(summary, ensure_ascii=False), flush=True)
    return summary
