"""Cac tinh huong deu goi TCP that va xac minh ket qua nghiep vu."""

import copy
import socket
import time

from .crypto import b64, canonical, open_envelope, seal, unb64
from .harness import require
from .presentation import short_nonce
from .protocol import recv_frame, send_frame


def flip(envelope, field):
    result = copy.deepcopy(envelope)
    if field == "meta":
        result["meta"]["sequence"] += 1
    else:
        data = bytearray(unb64(result[field]))
        data[0] ^= 1
        result[field] = b64(bytes(data))
    return result


def expect_closed(sock):
    try:
        recv_frame(sock)
    except (EOFError, ConnectionResetError, ConnectionAbortedError):
        return
    raise AssertionError("invalid message received a response")


def slide40(cluster, emit):
    with cluster.client(emit) as client:
        written = client.rpc("Write", "Balance", 500)
        read = client.rpc("Read", "Balance")
        require(
            written["ok"] and read == written and read["value"] == 500,
            "slide40 Write/Read failed",
        )
        sid = client.sid
    require(
        any(
            e["event"] == "ticket_generated" and e["session_id"] == sid
            for e in cluster.events("KDC")
        ),
        "KDC trace missing",
    )
    require(
        any(
            e["event"] == "established" and e["session_id"] == sid
            for e in cluster.events()
        ),
        "Bob trace missing",
    )
    emit(
        f"[CHECK] Read('Balance') = {read['value']} | revision={read['revision']} | ĐẠT."
    )
    return {"write": written, "read": read, "session_id": sid}


def integrity(cluster, emit):
    before = cluster.read("Balance")
    with cluster.client() as client:
        offset = len(cluster.events())
        send_frame(
            client.sock, flip(client.prepare("Write", "Balance", 999), "ciphertext")
        )
        emit(
            "[CLIENT] Đã gửi Write('Balance', 999) bị sửa 1 bit ciphertext (giữ MAC cũ)."
        )
        expect_closed(client.sock)
        event = cluster.rejection("BAD_MAC", offset)
        emit("[SERVER] BAD_MAC - từ chối gói bị sửa trước khi thực thi.")
    after = cluster.read("Balance")
    require(before == after, "tampered RPC changed the store")
    emit(
        f"[CHECK] Balance={after['value']!r} | revision trước={before['revision']}, sau={after['revision']} | ĐẠT."
    )
    return {"reason": event["reason"], "before": before, "after": after}


def replay(cluster, emit):
    with cluster.client() as client:
        accepted = client.rpc("Write", "Balance", 500)
        packet = copy.deepcopy(client.last_request)
        emit(
            f"[CLIENT] Ghi hợp lệ Balance={accepted['value']} | nonce={short_nonce(packet['meta']['nonce'])} | revision={accepted['revision']}."
        )
        offset = len(cluster.events())
        send_frame(client.sock, packet)
        emit(
            f"[CLIENT] Đã phát lại nguyên gói vừa ghi | cùng nonce={short_nonce(packet['meta']['nonce'])}."
        )
        expect_closed(client.sock)
        event = cluster.rejection("REPLAY", offset)
        emit("[SERVER] REPLAY - nonce đã dùng, từ chối thực thi lần hai.")
    after = cluster.read("Balance")
    require(after == accepted, "replayed RPC executed a second time")
    emit(
        f"[CHECK] Balance={after['value']!r} | revision trước phát lại={accepted['revision']}, sau={after['revision']} | ĐẠT."
    )
    return {"reason": event["reason"], "accepted": accepted, "after": after}


def confidentiality(cluster, emit):
    sentinel = "secret-value-lect09-7e8612"
    with cluster.client() as client:
        first = client.prepare("Write", "private", sentinel)
        second = client.prepare("Write", "private", sentinel)
        wire = canonical(first)
        require(
            first["iv"] != second["iv"] and first["ciphertext"] != second["ciphertext"],
            "IV reused",
        )
        require(
            sentinel.encode() not in wire and b64(client.key).encode() not in wire,
            "wire exposes secrets",
        )
        result = client.exchange(first)
        require(result["value"] == sentinel, "confidentiality request failed")
    emit("[CHECK] IV mới, ciphertext khác; gói tin không lộ plaintext/khóa | ĐẠT.")
    return {"fresh_iv": True, "plaintext_absent": True, "session_key_absent": True}


def authentication(cluster, emit):
    client = cluster.client()
    client.grant()
    offset = len(cluster.events())
    with socket.create_connection(
        cluster.config.addresses["Bob"], cluster.config.timeout
    ) as sock:
        send_frame(sock, client.opening())
        challenge = recv_frame(sock)
        decoded = open_envelope(
            client.key, challenge, "CHALLENGE", "bob:alice", client.sid
        )
        send_frame(
            sock,
            seal(
                client.key,
                {"rb_minus_one": decoded["rb"]},
                "PROOF",
                client.sid,
                "alice:bob",
            ),
        )
        expect_closed(sock)
    event = cluster.rejection("CHALLENGE", offset)
    emit("[CHECK] Đáp án R_B - 1 sai bị từ chối trước RPC | ĐẠT.")
    return {"reason": event["reason"]}


def expiry(cluster, emit):
    # Ticket duoc tao hop le bang khoa KDC cua bo test, nhung da het han.
    from .config import Config

    bob_key = Config.load(cluster.paths["Bob"]).keys["Bob"]
    client = cluster.client()
    client.grant()
    ticket = open_envelope(bob_key, client.ticket, "TICKET", "kdc:bob", client.sid)
    ticket.update(issued_at=time.time() - 10, expires_at=time.time() - 1)
    client.ticket = seal(bob_key, ticket, "TICKET", client.sid, "kdc:bob")
    offset = len(cluster.events())
    with socket.create_connection(
        cluster.config.addresses["Bob"], cluster.config.timeout
    ) as sock:
        send_frame(sock, client.opening())
        expect_closed(sock)
    event = cluster.rejection("EXPIRED", offset)
    emit("[CHECK] Ticket có MAC hợp lệ nhưng hết hạn bị từ chối | ĐẠT.")
    return {"reason": event["reason"]}


def network(cluster, emit):
    offset = len(cluster.events())
    with socket.create_connection(
        cluster.config.addresses["Bob"], cluster.config.timeout
    ) as sock:
        sock.sendall(b"\x00\x10\x00\x01")
        expect_closed(sock)
    cluster.rejection("BAD_FRAME", offset)
    result = cluster.read("Balance")
    require(result["ok"], "Bob did not recover after malformed frame")
    emit("[CHECK] Frame quá lớn bị từ chối; Bob vẫn phục vụ phiên mới | ĐẠT.")
    return {"reason": "BAD_FRAME", "recovered": True}


SCENARIOS = {
    "slide40": slide40,
    "integrity": integrity,
    "replay": replay,
    "authentication": authentication,
    "confidentiality": confidentiality,
    "expiry": expiry,
    "network": network,
}
DEFAULT_SCENARIOS = ("slide40", "integrity", "replay")
