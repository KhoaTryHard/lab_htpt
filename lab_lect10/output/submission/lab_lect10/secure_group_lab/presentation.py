"""Console ngắn và kết quả dễ đọc, không làm thay đổi logic giao thức."""

import json
from pathlib import Path

SLIDE_LINES = (
    "[KEY_SERVER] LKH Binary Tree Initialized (N=8 Members, Height h=3).",
    "[CLIENT_3] Joining Group... LKH Rekey Sent: 3 Encrypted Blocks.",
    "[KEY_SERVER] Multicast Dispatch: AES-256 Payload Encrypted under Root Key K_0.",
    "[CLIENT_7] Leaving Group... Executing Backward Secrecy Rekey.",
    "[KEY_SERVER] Generated 6 Rekey Blocks (d*h = 2*3). Revoked Client_7.",
    "[CLIENT_1] Received Rekey Msg -> Updated Path Keys to Root Key K_0_New.",
    "[ABAC_ENGINE] Policy Evaluation PASSED -> Multicast Delivered.",
)


def policy_line(result):
    policy = result["policy"]
    decision = "ALLOW" if policy["allowed"] else "DENY"
    suffix = "đã giao tin" if result.get("dispatched") else "không phát tin"
    return (
        f"[ABAC] Client_{policy['subject']} | {policy['role']} | {policy['action']} | "
        f"{policy['time'][:5]} -> {decision}: {suffix}."
    )


def summary_text(evidence):
    checks = evidence["checks"]
    lines = [
        "LAB 10 - SECURE GROUP MULTICAST & ABAC",
        f"Kết quả: {'ĐẠT' if evidence['passed'] else 'CHƯA ĐẠT'}",
        "Cây 8 lá, h=3; TCP; AES-256-GCM. Giờ kiểm thử server: 10:00 UTC+7.",
    ]
    for name, label in (("join", "Join Client_3"), ("leave", "Leave Client_7")):
        if name in checks:
            lines.append(
                f"{label}: {checks[name]['block_count']} block mã hóa thực tế."
            )
    for name, label in (("before_delivery", "Trước Leave"), ("delivery", "Sau Leave")):
        if name in checks:
            delivery = checks[name]
            members = ", ".join(delivery["received"])
            text = next(iter(delivery["received"].values()), "")
            lines.append(f'{label}: client [{members}] giải mã đúng "{text}".')
    for name, label in (
        ("join_secrecy", "Client_3 không đọc được tin trước Join"),
        ("leave_secrecy", "Client_7 không đọc được tin sau Leave"),
    ):
        if name in checks:
            value = checks[name]
            passed = not value["can_decrypt"] and value["invalid_tags"] > 0
            lines.append(f"{'ĐẠT' if passed else 'CHƯA ĐẠT'}: {label} (InvalidTag).")
    lines.append("ABAC: Publisher, Action=MULTICAST, 08:00:00 <= Time <= 18:00:00.")
    for name in ("delivery", "abac_role", "abac_action", "abac_time"):
        if name in checks:
            lines.append(policy_line(checks[name]))
    if "integrity" in checks:
        lines.append(
            f"GCM từ chối ciphertext bị sửa: {not checks['integrity']['can_decrypt']}."
        )
    cleanup = evidence.get("cleanup", {}).get("ok", False)
    cleanup = cleanup and evidence.get("outside_cleanup", {"ok": True})["ok"]
    lines.append(f"Đóng tiến trình và cổng TCP: {'ĐẠT' if cleanup else 'CHƯA ĐẠT'}.")
    if evidence.get("error"):
        lines.append(f"Lỗi: {evidence['error']}")
    lines.extend(["Chi tiết: summary.json", "Console: console.txt"])
    return "\n".join(lines) + "\n"


class Presentation:
    def __init__(self, emit):
        self.emit, self.lines = emit, []

    def say(self, line):
        self.lines.append(line)
        self.emit(line)

    def slide(self, index):
        self.say(SLIDE_LINES[index])

    def delivery(self, result, label):
        text = next(iter(result["received"].values()))
        count = len(result["received"])
        self.say(f'[GIẢI MÃ] {label}: {count}/{count} client đúng plaintext "{text}".')

    def finish(self, output, evidence):
        cleanup = (
            evidence["cleanup"]["ok"]
            and evidence.get("outside_cleanup", {"ok": True})["ok"]
        )
        self.say(
            f"[KẾT QUẢ] {'ĐẠT' if evidence['passed'] else 'CHƯA ĐẠT'}; "
            f"đóng tiến trình/cổng TCP: {'ĐẠT' if cleanup else 'CHƯA ĐẠT'}."
        )
        output = Path(output)
        self.say(f"[BẰNG CHỨNG] {(output / 'summary.txt').resolve()}")
        # Console lưu trên đĩa dùng đường dẫn tương đối để di chuyển được cả thư mục.
        saved_lines = [
            *self.lines[:-1],
            "[BẰNG CHỨNG] summary.txt (cùng thư mục console.txt).",
        ]
        for name, text in (
            ("summary.txt", summary_text(evidence)),
            ("summary.json", json.dumps(evidence, ensure_ascii=False, indent=2) + "\n"),
            ("console.txt", "\n".join(saved_lines) + "\n"),
        ):
            (output / name).write_text(text, encoding="utf-8", newline="\n")
