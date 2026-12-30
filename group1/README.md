# Hệ thống phân tán · Group 1 — Attendance Labs

Sáu bài chuyên cần theo [bảng yêu cầu của giảng viên](https://docs.google.com/spreadsheets/d/1TpEiiB_auiIDA9i59zaJcloZLdURmpsq/edit?gid=622720401#gid=622720401), tab Group 1, dòng 5–10. Xem [bảng đối chiếu từng tiêu chí](RUBRIC_CHECKLIST.md).

## Chạy demo trên Windows

Giải nén trước khi chạy. Mỗi thư mục là một bài độc lập. Mở PowerShell **bên trong thư mục của bài**. Dùng Python 3.12. Các bài 02, 03, 06, 07 và 12 chỉ cần thư viện chuẩn cho demo và test.

| Thư mục | Lệnh | Điểm cần quan sát |
|---|---|---|
| lab_lect1 | `uv run --frozen python -m latency_lab.web` | Mở http://127.0.0.1:3000, chọn RTT 1000 ms, so sánh A/B rồi Ctrl+C |
| lab_lect2 | `py -3.12 run.py --rpc-demo` | Đối chiếu request_id, địa chỉ node-c, số RPC và cleanup |
| lab_lect3 | `py -3.12 -m logical_clock_simulator --mode demo --output-dir output-demo` | P2 phát hiện xung đột trước khi gộp vector |
| lab_lect6 | `py -3.12 -m replication_lab` | Phân biệt hai và ba replica dừng |
| lab_lect7 | `py -3.12 -m session_proxy_lab` | S2 cũ phải đồng bộ trước khi trả Alice |
| lab_lect12 | `py -3.12 -m dfs_lab` | TTL, OPEN, phục hồi và so khớp nội dung file |

Riêng Lab 01 cần uv. Chạy `uv sync --frozen --python 3.12` trước lần đầu, cần mạng nếu thiếu gói trong cache. Benchmark dùng thêm Node.js 20 trở lên. Dừng form trước khi chạy `uv run --frozen python -m latency_lab.demo --output-dir reports/check` để giữ số đo mẫu.

Trong phiên bản GitHub, sáu thư mục nằm ở gốc repo. Trong bản ZIP, chúng nằm cạnh tài liệu này. Dùng trực tiếp từng thư mục, kể cả Lab 12 đã được xuất sẵn. Các hướng dẫn tạo lại gói riêng trong README từng bài chỉ dành cho người muốn xuất lại.

## Kiểm tra trước khi chạy

Mỗi thư mục có SHA256SUMS.json. Trong PowerShell tại thư mục từng bài, đối chiếu tệp gốc bằng lệnh sau.

```powershell
$manifest = Get-Content -Raw SHA256SUMS.json | ConvertFrom-Json
foreach ($entry in $manifest.PSObject.Properties) {
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $entry.Name).Hash -ne $entry.Value) {
        throw "Sai nội dung $($entry.Name)"
    }
}
```

Test Lab 01 dùng `uv run --frozen pytest -q`. Năm bài còn lại dùng `py -3.12 -m unittest discover -s tests -v`. Riêng Lab 02, đặt `$env:PYTHONPATH="src"` trong cửa sổ PowerShell của bài trước khi chạy unittest. Lệnh demo tự xác định đường dẫn.
