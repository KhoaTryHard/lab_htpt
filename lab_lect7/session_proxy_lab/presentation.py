"""Diễn giải bằng chứng RPC thành output ngắn để trình bày theo slide 37–38."""

PARTS = {
    "slide38": (
        "Read-Your-Writes (slide 38)",
        "Doc thay write cua chinh client da duoc ACK.",
    ),
    "monotonic-reads": (
        "Monotonic Reads",
        "Chuyen replica van doc cung gia tri hoac moi hon.",
    ),
    "wait-recovery": (
        "Tre dong bo va cho tai S3",
        "Read chi hoan tat sau khi S3 du lich su session.",
    ),
    "combined": ("Ket hop MR va RYW", "Replica dap ung ca lich su doc va ghi."),
    "timeout": ("Het han cho", "Tra loi loi khi chua du lich su session."),
    "alternate-source": (
        "Lay write set tu peer thay the",
        "Peer khac cung cap write khi origin dung.",
    ),
    "session-isolation": (
        "Nhieu session",
        "Lich su session doc lap; du lieu khong bi ghi lui.",
    ),
    "background-replication": (
        "Replication nen",
        "Cac replica hoi tu sau tre propagation.",
    ),
}


def session_line(reply: dict) -> str:
    return (
        f"[SESSION] V_read={tuple(reply['V_read'])}, V_write={tuple(reply['V_write'])}"
    )


def fetched_line(reply: dict) -> str:
    parts = []
    for fetch in reply["fetched"]:
        if fetch["ids"]:
            writes = ", ".join(f"W{sequence}" for _, sequence in fetch["ids"])
            parts.append(
                f"{writes} from {fetch['source']} -> Applying to {fetch['target']}"
            )
    return "[PROXY] Fetching missing Write Set " + "; ".join(parts) + "..."


def trace_lines(name: str, evidence: dict) -> list[str]:
    """Chỉ gọi sau khi kịch bản đã kiểm chứng; số liệu lấy từ response thực."""
    if name == "slide38":
        ack, reply = evidence["write"], evidence["read"]
        item, target = ack["write"], reply["server"]
        return [
            f"[CLIENT] Write W{item['sequence']} (Profile Name = {item['value']!r}) -> Sent to Server {ack['server']}",
            f"[{ack['server']}] Write ACK | Client V_write updated to {tuple(ack['V_write'])}",
            f"[SYSTEM] Routing Client Read R1 to Server {target}... {target} Clock = {tuple(evidence['stale_vector'])}",
            f"[PROXY] Validation Failed! {target} Clock {tuple(reply['vector_before'])} < Client V_write {tuple(reply['session_before']['V_write'])}",
            fetched_line(reply),
            f"[{target}] State Updated to {tuple(reply['vector'])} | Read R1 Executed -> Returns {reply['record']['value']!r}",
            "[CLIENT] Read-Your-Writes Guarantee Preserved!",
            session_line(reply),
        ]
    if name == "monotonic-reads":
        first, baseline, reply = (
            evidence[k] for k in ("first", "unprotected_read", "protected_read")
        )
        return [
            f"[CLIENT] Doc tai {first['server']} -> {first['record']['value']!r}",
            session_line(first),
            f"[DOI CHUNG] {baseline['server']} Clock={tuple(baseline['vector'])} -> {baseline['record']['value']!r} (khong bat MR)",
            f"[PROXY] {reply['server']} Clock={tuple(reply['vector_before'])} < V_read={tuple(reply['required'])}: cho dong bo",
            fetched_line(reply),
            f"[{reply['server']}] Clock={tuple(reply['vector'])} -> {reply['record']['value']!r}",
            session_line(reply),
        ]
    if name == "wait-recovery":
        reply, ack = evidence["read"], evidence["write"]
        target = reply["server"]
        return [
            f"[SYSTEM] Giu propagation {evidence['hold_ms']} ms: {target} Clock={tuple(evidence['stale_vector'])}",
            f"[PROXY] Read tai {target} dang cho | required={tuple(reply['required'])}",
            f"[CHECK] Sau {evidence['blocked_ms']:.0f} ms: read van chua hoan tat, {target} van chua co write",
            f"[SYSTEM] Cho phep replication W{ack['write']['sequence']} tu {ack['server']} sang {target}",
            f"[{target}] Clock={tuple(reply['vector'])} -> {reply['record']['value']!r} | cho thuc te {evidence['waited_ms']:.0f} ms",
            "[CHECK] recovery=wait: proxy khong fetch write set.",
            session_line(reply),
        ]
    return []
