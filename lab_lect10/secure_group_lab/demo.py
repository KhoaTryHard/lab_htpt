"""Kịch bản slide 39; mọi khẳng định gắn với kết quả từ socket/AES-GCM."""

import copy
import json
import os
from pathlib import Path

from .crypto import b64, unb64
from .harness import Cluster


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def run_demo(output, emit=print, extended=False):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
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
            emit(
                "[DEMO] Đồng hồ kiểm thử phía server: 10:00 Asia/Saigon; TCP localhost, 9 tiến trình."
            )
            emit("[KEY_SERVER] LKH Binary Tree Initialized (N=8 Members, Height h=3).")
            require(
                all(group.status(m)["key_count"] == 4 for m in range(1, 9)),
                "initial path holdings",
            )
            require(group.request(3, "LEAVE")["ok"], "preparation leave")
            past = group.request(
                1,
                "MULTICAST",
                action="MULTICAST",
                payload="Recorded while Client_3 was absent",
            )
            require(past["ok"], "past message dispatch")
            emit(
                "[CHUẨN BỊ] Client_3 tạm rời; đã ghi ciphertext trong lúc vắng mặt để kiểm tra Join."
            )
            joined = group.request(3, "JOIN")
            require(
                joined.get("ok") and joined["block_count"] == 3,
                "join has three actual blocks",
            )
            emit("[CLIENT_3] Joining Group... LKH Rekey Sent: 3 Encrypted Blocks.")
            probe_join = group.probe(3, past["envelope"])
            require(
                not probe_join["can_decrypt"] and probe_join["invalid_tags"] > 0,
                "joiner cannot decrypt past",
            )
            evidence["checks"]["join_secrecy"] = probe_join
            evidence["checks"]["join"] = joined
            first = group.request(
                1,
                "MULTICAST",
                action="MULTICAST",
                payload="Secure group message before Client_7 leaves",
            )
            require(
                first["ok"] and len(first["received"]) == 8, "eight recipients decrypt"
            )
            emit(
                "[KEY_SERVER] Multicast Dispatch: AES-256 Payload Encrypted under Root Key K_0."
            )
            require(group.snapshot(7, "before-leave")["ok"], "snapshot departing keys")
            emit("[CLIENT_7] Leaving Group... Executing Backward Secrecy Rekey.")
            left = group.request(7, "LEAVE")
            require(
                left.get("ok") and left["block_count"] == 6,
                "leave has six actual blocks",
            )
            emit("[KEY_SERVER] Generated 6 Rekey Blocks (d*h = 2*3). Revoked Client_7.")
            require(group.status(1)["root"] == left["root"], "client1 updated root")
            emit(
                "[CLIENT_1] Received Rekey Msg -> Updated Path Keys to Root Key K_0_New."
            )
            future = group.request(
                1,
                "MULTICAST",
                action="MULTICAST",
                payload="Secure group message after Client_7 leaves",
            )
            require(
                future["ok"]
                and len(future["received"]) == 7
                and 7 not in future["recipients"],
                "seven recipients decrypt",
            )
            emit("[ABAC_ENGINE] Policy Evaluation PASSED -> Multicast Delivered.")
            probe_leave = group.probe(
                7, future["envelope"], snapshot="before-leave", rekeys=[left["rekey"]]
            )
            require(
                not probe_leave["can_decrypt"]
                and probe_leave["invalid_tags"] > 0
                and probe_leave["rekey_blocks_decrypted"] == 0,
                "departing member cannot decrypt future, even with rekey packets",
            )
            evidence["checks"]["leave_secrecy"] = probe_leave
            evidence["checks"]["leave"] = left
            evidence["checks"]["delivery"] = future
            emit(
                "[KIỂM CHỨNG] ĐẠT: Client_3 không đọc được tin quá khứ; AES-GCM từ chối khóa mới."
            )
            emit(
                "[KIỂM CHỨNG] ĐẠT: Client_7 không đọc được tin mới, kể cả khi có đủ 6 block rekey."
            )
            role = group.request(
                2, "MULTICAST", action="MULTICAST", payload="Denied role"
            )
            action = group.request(
                1, "MULTICAST", action="WRITE", payload="Denied action"
            )
            require(
                role.get("reason") == "ROLE_DENIED" and not role["dispatched"],
                "role denied",
            )
            require(
                action.get("reason") == "ACTION_DENIED" and not action["dispatched"],
                "action denied",
            )
            evidence["checks"]["abac_role"] = role
            evidence["checks"]["abac_action"] = action
            emit(
                "[ABAC_ENGINE] ĐẠT: Subscriber và Action=WRITE bị từ chối, không phát multicast."
            )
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
                denied_revoked = group.request(
                    7, "MULTICAST", action="MULTICAST", payload="revoked"
                )
                require(
                    not duplicate["ok"]
                    and not absent["ok"]
                    and denied_revoked["reason"] == "NOT_MEMBER",
                    "membership edge cases",
                )
                rejoin = group.request(7, "JOIN")
                require(rejoin["ok"] and rejoin["block_count"] == 3, "rejoin seven")
                again = group.request(
                    1, "MULTICAST", action="MULTICAST", payload="All eight after rejoin"
                )
                require(again["ok"] and len(again["received"]) == 8, "rejoin delivery")
                evidence["checks"]["extended"] = {
                    "duplicate": duplicate,
                    "absent": absent,
                    "revoked": denied_revoked,
                    "rejoin": rejoin,
                    "delivery": again,
                }
        require(cluster.cleanup["ok"], "primary cluster cleanup")
        # Cụm ABAC riêng có đồng hồ server 19:00; client không sửa được giờ.
        outside = Cluster(output / "outside-hours", capacity=2, demo_time="19:00:00")
        with outside as group:
            denied = group.request(
                1, "MULTICAST", action="MULTICAST", payload="Outside allowed hours"
            )
            require(
                denied.get("reason") == "TIME_DENIED" and not denied["dispatched"],
                "outside hours denied",
            )
            require(
                all(not group.status(m)["deliveries"] for m in (1, 2)),
                "denial has no delivery",
            )
            evidence["checks"]["abac_time"] = denied
        require(outside.cleanup["ok"], "outside hours cleanup")
        emit(
            "[ABAC_ENGINE] ĐẠT: Publisher lúc 19:00 bị từ chối bằng đồng hồ kiểm thử phía server."
        )
        emit(
            "[KIỂM CHỨNG] ĐẠT: thành viên hợp lệ giải mã đúng; ciphertext bị sửa bị GCM từ chối."
        )
        evidence["passed"] = True
    except BaseException as exc:
        evidence["error"] = f"{type(exc).__name__}: {exc}"
        emit(f"[KẾT QUẢ] CHƯA ĐẠT: {evidence['error']}")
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
        (output / "summary.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    emit(
        f"[KẾT QUẢ] {'ĐẠT' if evidence['passed'] else 'CHƯA ĐẠT'}; đã kiểm tra đóng tiến trình và cổng TCP."
    )
    emit(f"[BẰNG CHỨNG] {(output / 'summary.json').resolve()}")
    return evidence
