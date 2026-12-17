"""Kịch bản slide 39; mỗi kết quả hiển thị đều được kiểm chứng từ TCP/AES-GCM."""

import copy
import os
from pathlib import Path

from .crypto import b64, unb64
from .harness import Cluster
from .presentation import Presentation, policy_line


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def require_delivery(result, members, plaintext):
    expected = {str(m): plaintext for m in members}
    require(
        result.get("ok") is True and result.get("dispatched") is True,
        "multicast must be delivered",
    )
    require(
        sorted(result.get("recipients", [])) == sorted(members),
        "recipient set mismatch",
    )
    require(
        result.get("received") == expected,
        "decrypted plaintext or ACK members mismatch",
    )


def deliveries(group, members):
    return {m: group.status(m)["deliveries"] for m in members}


def require_denied(group, member, reason, action="MULTICAST"):
    members = range(1, group.capacity + 1)
    before = deliveries(group, members)
    result = group.request(member, "MULTICAST", action=action, payload="Denied message")
    require(
        result.get("reason") == reason
        and result.get("ok") is False
        and result.get("dispatched") is False,
        f"ABAC must deny: {reason}",
    )
    require(
        deliveries(group, members) == before, "ABAC denial changed client deliveries"
    )
    result["no_delivery_verified"] = True
    return result


def run_demo(output, emit=print, extended=False):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    view = Presentation(emit)
    evidence = {
        "passed": False,
        "checks": {},
        "demo_time": "10:00:00 Asia/Saigon",
        "controller_pid": os.getpid(),
    }
    cluster = Cluster(output / "cluster")
    outside = None
    try:
        with cluster as group:
            evidence["pids"] = {n: p.pid for n, p in group.processes.items()}
            view.say(
                "[DEMO] TCP: 1 server + 8 client; AES-256-GCM; giờ kiểm thử server 10:00 (UTC+7)."
            )
            view.say("--- 1. LKH VÀ AES-GCM ---")
            view.slide(0)
            require(
                all(group.status(m)["key_count"] == 4 for m in range(1, 9)),
                "initial path holdings",
            )
            require(group.request(3, "LEAVE")["ok"], "preparation leave")
            past_text = "Tin khi Client_3 vắng mặt"
            past = group.request(1, "MULTICAST", action="MULTICAST", payload=past_text)
            require_delivery(past, [1, 2, 4, 5, 6, 7, 8], past_text)
            view.say(
                "[CHUẨN BỊ] Client_3 tạm rời; ghi ciphertext khi vắng mặt, sau đó Join lại."
            )
            joined = group.request(3, "JOIN")
            require(
                joined.get("ok")
                and joined["block_count"] == len(joined["rekey"]["blocks"]) == 3,
                "join has three actual blocks",
            )
            view.slide(1)
            probe_join = group.probe(3, past["envelope"])
            require(
                not probe_join["can_decrypt"] and probe_join["invalid_tags"] > 0,
                "joiner cannot decrypt past",
            )
            evidence["checks"]["join_secrecy"] = probe_join
            evidence["checks"]["join"] = joined
            first_text = "Xin chào nhóm"
            first = group.request(
                1, "MULTICAST", action="MULTICAST", payload=first_text
            )
            require_delivery(first, list(range(1, 9)), first_text)
            evidence["checks"]["before_delivery"] = first
            view.slide(2)
            view.delivery(first, "Trước Leave")
            require(group.snapshot(7, "before-leave")["ok"], "snapshot departing keys")
            view.slide(3)
            left = group.request(7, "LEAVE")
            require(
                left.get("ok")
                and left["block_count"] == len(left["rekey"]["blocks"]) == 6,
                "leave has six actual blocks",
            )
            view.slide(4)
            require(group.status(1)["root"] == left["root"], "client1 updated root")
            view.slide(5)
            future_text = "Tin sau khi Client_7 rời"
            future = group.request(
                1, "MULTICAST", action="MULTICAST", payload=future_text
            )
            require_delivery(future, [1, 2, 3, 4, 5, 6, 8], future_text)
            view.slide(6)
            view.delivery(future, "Sau Leave, loại Client_7")
            probe_leave = group.probe(
                7, future["envelope"], snapshot="before-leave", rekeys=[left["rekey"]]
            )
            require(
                not probe_leave["can_decrypt"]
                and probe_leave["invalid_tags"] > 0
                and probe_leave["rekey_blocks_decrypted"] == 0,
                "departing member cannot decrypt future with all rekey packets",
            )
            evidence["checks"]["leave_secrecy"] = probe_leave
            evidence["checks"]["leave"] = left
            evidence["checks"]["delivery"] = future
            view.say("--- 2. HAI KIỂM CHỨNG BẢO MẬT ---")
            view.say(
                "[ĐẠT] Client_3: khóa mới không giải mã được ciphertext trước Join (InvalidTag)."
            )
            view.say(
                "[ĐẠT] Client_7: khóa cũ + 6 block rekey không đọc được tin sau Leave (InvalidTag)."
            )
            view.say("--- 3. ABAC ---")
            view.say(
                "[POLICY] Thành viên hoạt động, Publisher, MULTICAST, 08:00 <= Time <= 18:00 (giờ server)."
            )
            view.say(policy_line(future))
            role = require_denied(group, 2, "ROLE_DENIED")
            action = require_denied(group, 1, "ACTION_DENIED", action="WRITE")
            evidence["checks"]["abac_role"] = role
            evidence["checks"]["abac_action"] = action
            view.say(policy_line(role))
            view.say(policy_line(action))
            tampered = copy.deepcopy(future["envelope"])
            raw = bytearray(unb64(tampered["ciphertext"]))
            raw[0] ^= 1
            tampered["ciphertext"] = b64(raw)
            integrity = group.probe(1, tampered)
            require(
                not integrity["can_decrypt"] and integrity["invalid_tags"] > 0,
                "tamper rejected",
            )
            evidence["checks"]["integrity"] = integrity
            if extended:
                duplicate = group.request(1, "JOIN")
                absent = group.request(7, "LEAVE")
                revoked = require_denied(group, 7, "NOT_MEMBER")
                require(
                    not duplicate["ok"] and not absent["ok"], "membership edge cases"
                )
                rejoin = group.request(7, "JOIN")
                require(rejoin["ok"] and rejoin["block_count"] == 3, "rejoin seven")
                again_text = "Tám thành viên sau khi Join lại"
                again = group.request(
                    1, "MULTICAST", action="MULTICAST", payload=again_text
                )
                require_delivery(again, list(range(1, 9)), again_text)
                evidence["checks"]["extended"] = {
                    "duplicate": duplicate,
                    "absent": absent,
                    "revoked": revoked,
                    "rejoin": rejoin,
                    "delivery": again,
                }
        require(cluster.cleanup["ok"], "primary cluster cleanup")
        outside = Cluster(output / "outside-hours", capacity=2, demo_time="19:00:00")
        with outside as group:
            denied = require_denied(group, 1, "TIME_DENIED")
            evidence["checks"]["abac_time"] = denied
        require(outside.cleanup["ok"], "outside hours cleanup")
        view.say(policy_line(denied))
        evidence["passed"] = True
    except BaseException as exc:
        evidence["error"] = f"{type(exc).__name__}: {exc}"
        view.say(f"[LỖI] {evidence['error']}")
        if isinstance(exc, KeyboardInterrupt):
            evidence["interrupted"] = True
    finally:
        evidence["cleanup"] = cluster.close()
        if outside:
            evidence["outside_cleanup"] = outside.close()
        if not evidence["cleanup"]["ok"] or (
            outside and not evidence["outside_cleanup"]["ok"]
        ):
            evidence["passed"] = False
        view.finish(output, evidence)
    return evidence
