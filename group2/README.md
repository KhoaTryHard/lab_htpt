# Group 2 — Midterm Exam Labs

Sáu bài chạy độc lập trên Python 3.12.10. Mở PowerShell trong thư mục từng bài. Với Lab 04, 05, 08 dùng Python chuẩn. Với Lab 09, 10, 11 tạo môi trường riêng trước khi chạy lệnh trong bảng.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

| Bài | Lệnh demo | Test | Điểm cần chỉ trên màn hình |
|---|---|---:|---|
| 04 | `py -3.12 -m leader_election` | 24 | P5 dừng, P4 nhận vai trò leader |
| 05 | `py -3.12 -m twopc demo` | 40 | READY giữ khóa, phục hồi từ WAL |
| 08 | `py -3.12 -m gossip_quorum_lab` | 40 | S4 nhận bản mới rồi cả cụm nhận tombstone |
| 09 | `.\.venv\Scripts\python.exe -m secure_rpc_lab` | 45 | Balance và revision sau khi yêu cầu bị từ chối |
| 10 | `.\.venv\Scripts\python.exe -m secure_group_lab` | 26 | Join, Leave, hai lần InvalidTag và bốn quyết định ABAC |
| 11 | `.\.venv\Scripts\python.exe -m order_service_lab` | 36 | Pay thay liên kết, DELETE trả 409, Ship thành công |

Chạy `python -m unittest discover -s tests -v` bằng đúng trình thông dịch trong bảng thay cho python. Tổng 211 test gồm 209 test ban đầu và hai test hồi quy Lab 04. Tám test công cụ Lab 10 được chạy riêng trong repo. Mỗi README có chi tiết cài đặt và hướng dẫn demo. [Bảng đối chiếu](RUBRIC_CHECKLIST.md) chỉ các tệp cần mở.

Mỗi SHA256SUMS.json chứa đường dẫn tương đối và SHA-256 của từng tệp gốc trong bài. Kiểm tra từ thư mục bài bằng PowerShell trước hoặc sau demo.

```powershell
$files = Get-Content -Raw SHA256SUMS.json | ConvertFrom-Json
$files.PSObject.Properties | ForEach-Object {
    if ((Get-FileHash -LiteralPath $_.Name -Algorithm SHA256).Hash -ne $_.Value) { throw $_.Name }
}
```

Các đường dẫn runs trong trace mô tả lần chạy gốc. Demo sinh dữ liệu mới trên máy chạy. Không chia sẻ thư mục runtime có chứa khóa tạm của mô phỏng.
