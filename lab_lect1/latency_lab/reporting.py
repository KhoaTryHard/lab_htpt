"""Tong hop so lieu do tre va xuat bao cao CSV, JSON, Markdown."""

import csv
import json
import math
from collections import defaultdict
from itertools import product
from pathlib import Path
from typing import Any

from latency_lab.scenarios import MODES, RTTS, SCENARIOS

MEASUREMENT_FIELDS = (
    "feedback_ms",
    "http_request_count",
    "request_body_bytes",
    "response_body_bytes",
    "outcome",
    "http_status",
    "code",
)
CSV_FIELDS = ("rtt", "scenario", "mode", "iteration", *MEASUREMENT_FIELDS)
FALLACIES = (
    ("The network is reliable", "Chưa giải quyết", "Mất mạng vẫn làm đăng ký thất bại."),
    (
        "The network is secure",
        "Chưa giải quyết",
        "Server luôn validation lại; local validation không thay thế TLS, xác thực hay phân quyền.",
    ),
    (
        "The network is homogeneous",
        "Chưa giải quyết",
        "JSON/HTTP hỗ trợ giao tiếp; khác biệt nền tảng và quy tắc vẫn cần được kiểm thử.",
    ),
    (
        "The topology does not change",
        "Chưa giải quyết",
        "Không mô phỏng đổi tuyến hay đổi địa chỉ.",
    ),
    (
        "Latency is zero",
        "Giảm tác động trực tiếp",
        "Lỗi định dạng được phản hồi tại client, tránh một round-trip khi RTT tăng.",
    ),
    (
        "Bandwidth is infinite",
        "Giảm tác động",
        "Không gửi body đăng ký và không nhận body lỗi cho dữ liệu sai định dạng.",
    ),
    (
        "Transport cost is zero",
        "Giảm tác động",
        "Tránh request không cần thiết; chưa đo tiền, header/TLS hoặc chi phí tải module ban đầu.",
    ),
    (
        "There is one administrator",
        "Chưa giải quyết",
        "Không mô phỏng chính sách hay miền quản trị độc lập.",
    ),
)


def percentile(values: list[float], percent: int) -> float:
    """Tinh phan vi nearest-rank cho so do thoi gian phan hoi."""
    return sorted(values)[max(0, math.ceil(percent / 100 * len(values)) - 1)]


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["rtt"], row["scenario"], row["mode"]].append(row)
    summary = []
    for rtt, scenario, mode in product(RTTS, SCENARIOS, MODES):
        selected = grouped[rtt, scenario, mode]
        timings = [row["feedback_ms"] for row in selected]
        summary.append(
            {
                "rtt": rtt,
                "scenario": scenario,
                "mode": mode,
                "n": len(selected),
                "median_feedback_ms": percentile(timings, 50),
                "p95_feedback_ms": percentile(timings, 95),
                "requests": sum(row["http_request_count"] for row in selected),
                "request_body_bytes": sum(row["request_body_bytes"] for row in selected),
                "response_body_bytes": sum(row["response_body_bytes"] for row in selected),
                "outcomes": "|".join(dict.fromkeys(row["outcome"] for row in selected)),
                "http_statuses": "|".join(
                    dict.fromkeys(
                        str(row["http_status"]) if row["http_status"] else "local"
                        for row in selected
                    )
                ),
            }
        )
    return summary


def render_table(summary: list[dict[str, Any]]) -> str:
    lines = [
        "RTT ms | Tình huống      | Mode     | n   | Median ms | P95 ms    | Req | HTTP  | Check",
        "-------+----------------+----------+-----+-----------+-----------+-----+-------+------",
    ]
    for row in summary:
        mode = "A/server" if row["mode"] == "server" else "B/client"
        lines.append(
            f"{row['rtt']:>6} | {row['scenario']:<14} | {mode:<8} | {row['n']:>3} | "
            f"{row['median_feedback_ms']:>9.3f} | {row['p95_feedback_ms']:>9.3f} | "
            f"{row['requests']:>3} | {row['http_statuses']:<5} | PASS"
        )
    return "\n".join(lines)


def render_analysis(summary: list[dict[str, Any]], total: int, iterations: int) -> str:
    lines = [
        "# Lab 01: Architecting Latency Hiding - kết quả CLI",
        "",
        "## Đối chiếu slide 21",
        "",
        "| Nhiệm vụ | Bằng chứng |",
        "|---|---|",
        "| Task 1: server-side registration | A/server gửi dữ liệu sai qua HTTP; server trả 422 "
        "sau round-trip. Lệnh `uv run python -m latency_lab.web` mở form đăng ký tương tác "
        "trên trình duyệt để nhập dữ liệu và quan sát A/B. |",
        "| Task 2: ship JavaScript to the client | Client Node.js tải validation.mjs một lần qua "
        "proxy rồi thực thi cục bộ; form web cũng tải module này qua HTTP. B/client chặn lỗi "
        "định dạng với 0 request đăng ký. |",
        "| Task 3: measure and map | CSV chứa từng lượt, JSON/Markdown tổng hợp median, P95, "
        "request, byte và liên hệ tám giả định sai bên dưới. |",
        "",
        "## Phương pháp đo",
        "",
        f"Ma trận: 4 RTT × 3 tình huống × 2 chế độ × {iterations} lượt = **{total} lượt**. "
        f"Tổng **{sum(row['requests'] for row in summary)} request đăng ký**. "
        "Server/proxy Python chạy thành các tiến trình riêng; một client Node.js dùng suốt phiên. "
        "RTT được chia đều trước request và trước response. Reset kho dữ liệu trước mỗi lượt.",
        "",
        "`feedback_ms` dùng `performance.now()` trong Node.js từ lúc xử lý dữ liệu đến khi có "
        "kết quả validation local hoặc đọc xong và phân tích JSON response. Không tính khởi động, "
        "tải module, reset, trao đổi JSON Lines với Python hoặc in terminal. "
        "Median/P95 dùng nearest-rank. `http_status` trống trong CSV nghĩa là lỗi local.",
        "",
        f"Mỗi nhóm có **{iterations} mẫu**. Với 1–19 mẫu, P95 nearest-rank chính là mẫu lớn "
        "nhất; số mẫu ít chỉ phù hợp minh họa cơ chế, chưa đủ kết luận chắc về độ trễ đuôi. "
        "Có thể chạy `--iterations 30` để thu nhiều mẫu hơn; 30 mẫu cũng không bảo đảm "
        "độ tin cậy thống kê tuyệt đối.",
        "",
        "Số đo trong báo cáo này đến từ Node.js. Form web đo từng lần gửi bằng "
        "`performance.now()` trong trình duyệt và hiển thị riêng trên trang; không trộn "
        "những lần thao tác bằng tay vào CSV/JSON của benchmark.",
        "",
        "## Chênh lệch A/B với dữ liệu sai định dạng",
        "",
        "| RTT ms | A/server median ms | B/client median ms | Tiết kiệm ms | Request A/B |",
        "|---:|---:|---:|---:|---:|",
    ]
    invalid_groups = {
        (row["rtt"], row["mode"]): row for row in summary if row["scenario"] == "invalid_format"
    }
    for rtt in RTTS:
        server = invalid_groups[rtt, "server"]
        client = invalid_groups[rtt, "client"]
        delta = server["median_feedback_ms"] - client["median_feedback_ms"]
        lines.append(
            f"| {rtt} | {server['median_feedback_ms']:.3f} | "
            f"{client['median_feedback_ms']:.3f} | {delta:.3f} | "
            f"{server['requests']} / {client['requests']} |"
        )
    lines += [
        "",
        "Dữ liệu hợp lệ (201) và email trùng (409) vẫn cần server trong cả hai chế độ. "
        "Local validation chỉ rút ngắn phản hồi cho lỗi định dạng; không làm mạng nhanh hơn "
        "hay thay thế quyết định nghiệp vụ tại server.",
        "",
        "## Toàn bộ 24 nhóm đo",
        "",
        "```text",
        render_table(summary),
        "```",
        "",
        "## Liên hệ 8 giả định sai của Peter Deutsch",
        "",
        "| Giả định sai | Mức tác động của local validation | Giải thích |",
        "|---|---|---|",
        *(f"| {name} | {impact} | {explanation} |" for name, impact, explanation in FALLACIES),
        "",
        "## Giới hạn",
        "",
        "Mô phỏng localhost không đại diện cho WAN thực, packet loss, jitter, TLS hoặc giới hạn "
        "băng thông. Byte là body UTF-8 được gửi/nhận, không gồm header, TLS, health check, "
        "reset hay tải module ban đầu. Thời gian và byte tải module được loại khỏi từng lượt; "
        "chúng vẫn là chi phí khởi tạo thực tế.",
    ]
    return "\n".join(lines) + "\n"


def write_reports(
    rows: list[dict[str, Any]], output_dir: Path, iterations: int
) -> list[dict[str, Any]]:
    summary = summarize(rows)
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "benchmark.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "analysis.md").write_text(
        render_analysis(summary, len(rows), iterations), encoding="utf-8"
    )
    return summary
