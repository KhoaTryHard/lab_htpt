# lab_htpt — Thực hành Hệ thống phân tán

Repo tổng hợp các bài thực hành môn Hệ thống phân tán. Mỗi lab có thư mục riêng, tài liệu và cách chạy độc lập. Lịch sử commit của các repo `lab_lect1`, `lab_lect2`, `lab_lect3` được giữ lại khi gom vào repo này.

[Báo cáo kiểm toán 12 lab](AUDIT.md) · [Group 1](group1/README.md) · [Group 2](group2/README.md)

## Group 1 — Attendance Labs

[Hướng dẫn demo](group1/README.md) · [Đối chiếu rubric](group1/RUBRIC_CHECKLIST.md)

Bắt đầu từ thư mục gốc, chuyển vào từng lab trước khi chạy. Python 3.12 là môi trường kiểm chứng chung. Lab 01 dùng uv và Node.js 20+ cho benchmark. Lab 02 không yêu cầu Docker khi chạy bằng run.py. Các nhóm bài có thể chạy độc lập.

## Danh sách lab

| Thư mục | Chủ đề | Nội dung hiện có |
| --- | --- | --- |
| [lab_lect1](lab_lect1/README.md) | Latency hiding | Ứng dụng đăng ký client/server, proxy mô phỏng độ trễ, benchmark và báo cáo |
| [lab_lect2](lab_lect2/README.md) | Distributed communication and naming | RPC qua TCP, registry Chord, messaging và Docker Compose |
| [lab_lect3](lab_lect3/README.md) | Time and synchronization | Mô phỏng Lamport clock và vector clock |
| [lab_lect4](lab_lect4/README.md) | Processes and coordination | Ring leader election, kiểm thử và báo cáo kiến trúc |
| [lab_lect5](lab_lect5/README.md) | Transactions and fault tolerance | 2PC, WAL và recovery |
| [lab_lect6](lab_lect6/README.md) | Quorum-based KV | Gifford, cấu hình đọc/ghi, crash và phục hồi |
| [lab_lect7](lab_lect7/README.md) | Client-centric consistency | Proxy TCP và 3 replica, Monotonic Reads, Read-Your-Writes, demo và báo cáo |
| [lab_lect8](lab_lect8/README.md) | Gossip và quorum | 5 replica TCP, Gifford voting, Push-Pull hai giây, tombstone, demo và báo cáo |
| [lab_lect9](lab_lect9/README.md) | Security: Secure RPC và KDC | 3 tiến trình TCP, Needham-Schroeder, AES-CBC, HMAC-SHA256, nonce chống phát lại, demo và báo cáo |
| [lab_lect10](lab_lect10/README.md) | Secure Group Multicast và ABAC | LKH nhị phân, 9 tiến trình TCP, AES-256-GCM, ABAC, demo slide 39 và báo cáo |
| [lab_lect11](lab_lect11/README.md) | RESTful Web Service và OpenAPI | FastAPI, CRUD đơn hàng, JWT Bearer, HATEOAS Pay/Cancel/Ship, OpenAPI 3.0.3, demo và báo cáo |
| [lab_lect12](lab_lect12/README.md) | Distributed File Systems | Server và 3 client TCP, FileHandle/VFS, Close-to-Open/TTL, chunk replication 2x, recovery và báo cáo |

## Group 2 — Midterm Exam Labs

Đã kiểm chứng 211 test chức năng (gồm hai test hồi quy Lab 04), 8 test công cụ Lab 10 và sáu demo. Xem [bộ nộp](group2/README.md), [24 tiêu chí](group2/RUBRIC_CHECKLIST.md) và [biên bản kiểm tra ZIP](group2/verification.json). Các lệnh dùng PowerShell từ thư mục gốc.

### Lab 4 — Ring leader election

```powershell
Push-Location lab_lect4
py -3.12 -m unittest discover -s tests -v
py -3.12 -m leader_election --log-dir logs
Pop-Location
```

Demo tự chọn năm cổng localhost khả dụng và tự kết thúc sau khi xác minh bầu được P4 khi P5 dừng. Xem [hướng dẫn lab 4](lab_lect4/README.md) để theo dõi trace, chạy stress test và tạo lại báo cáo.

### Lab 5 — Two-Phase Commit

Trong thư mục lab_lect5, chạy `py -3.12 -m twopc demo` và `py -3.12 tools/check_evidence.py` để đối chiếu 12 WAL. Xem [hướng dẫn 2PC](lab_lect5/README.md).

### Lab 8 — Gossip & Quorum Simulator

```powershell
Push-Location lab_lect8
python -m gossip_quorum_lab
python -m unittest discover -s tests -v
Pop-Location
```

Python 3.11+, chỉ dùng thư viện chuẩn. Demo tự mở và đóng proxy cùng năm replica
TCP; trình bày quorum đọc/ghi, Bob, Push-Pull hai chiều và gossip nền lan truyền
tombstone. Xem [hướng dẫn Lab 8](lab_lect8/README.md) để chạy tám kịch bản kiểm
chứng, đọc báo cáo PDF và chuẩn bị thư mục source nộp bài.

### Lab 9 — Secure RPC và KDC

```powershell
Push-Location lab_lect9
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m secure_rpc_lab
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Pop-Location
```

Demo tự chạy ba tiến trình Client/KDC/Bob, trình bày trace slide 40, sửa gói tin
và phát lại bị từ chối. Xem [hướng dẫn Lab 9](lab_lect9/README.md) để chạy ba
terminal độc lập, đọc báo cáo PDF và xuất thư mục nộp bài có hash.

### Lab 10 — Secure Group Multicast và ABAC

```powershell
Push-Location lab_lect10
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m secure_group_lab
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Pop-Location
```

Demo chạy Key Server và tám client TCP, giữ output mẫu slide 39 với Join ba
block và Leave sáu block mã hóa thật. Kiểm chứng Join/Leave secrecy bằng
AES-GCM và ABAC theo role, action, giờ server. Xem [hướng dẫn Lab 10](lab_lect10/README.md)
để đọc báo cáo và xuất bộ source nộp bài độc lập.

### Lab 11 — RESTful Order Management và OpenAPI

```powershell
Push-Location lab_lect11
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m order_service_lab
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Pop-Location
```

Demo gọi HTTP thật, trình bày đúng ba dòng trace slide 39 cho đơn 102, rồi kiểm
chứng CRUD, HATEOAS, JWT và OpenAPI 3.0.3. Xem [hướng dẫn Lab 11](lab_lect11/README.md)
để thử Swagger, đọc báo cáo PDF và xuất thư mục nộp đã kiểm chứng độc lập.

## Dựng lại hai bộ nộp từ bản clone sạch

Chạy từ thư mục gốc bằng PowerShell với Git, Python 3.12, uv và Node.js 20 trở lên. Cần kết nối mạng để cài dependency. Tài liệu bài giảng là nguồn tham khảo bên ngoài. Các báo cáo và bằng chứng thực thi nằm trong từng lab.

```powershell
py -3.12 -m unittest group2.test_release -v
py -3.12 group1/package.py
py -3.12 group2/package.py
```

Group 1 tự xuất Lab 12, chạy test và demo của bản độc lập, sau đó cập nhật chứng nhận trong thư mục docs của Lab 12. Group 2 tạo bản xuất tạm của Lab 08–11 từ nguồn và bằng chứng đã xác minh. Hai lệnh vẫn nhận `--dfs` và `--exports` nếu có sẵn bản xuất đã kiểm tra. Tham số `--parent` đổi thư mục đích mặc định `../submissions`. Nếu thay đổi mã nguồn, hãy chạy lại công cụ kiểm chứng và dựng báo cáo của lab đó trước khi đóng gói.

Mỗi lệnh in đường dẫn ZIP mới. Thay tên ví dụ bằng đúng tên vừa in, sau đó chạy hai lệnh dưới đây. Chỉ dùng ZIP tin cậy vì quy trình sẽ thực thi mã bên trong.

```powershell
py -3.12 group1/verify_archive.py "../submissions/Group1-Attendance-Labs-YYYYMMDD-HHMMSS.zip" "../submissions/check-group1.json"
py -3.12 group2/verify_archive.py "../submissions/Group2-Midterm-Exam-Labs-YYYYMMDD-HHMMSS.zip" --report "../submissions/check-group2.json"
```

Công cụ giải nén từng ZIP vào thư mục tạm, đối chiếu manifest, chạy test và demo, rồi kiểm tra lại các tệp gốc. Lab 01 dùng 24 lượt khi kiểm tra ZIP và 120 lượt cho benchmark đầy đủ. Xem [biên bản Group 1](group1/verification.json) và [biên bản Group 2](group2/verification.json).

## Kiểm tra tự động

GitHub Actions chọn Lab 01–10 theo tệp thay đổi, chạy toàn nhóm khi sửa công cụ dùng chung. Mỗi job Windows kiểm tra cú pháp bằng Ruff, chạy bộ test và demo của một lab, tối đa 20 phút. Lab 11 và 12 giữ workflow riêng. Các thay đổi bằng chứng cũng được kiểm tra với SHA-256 của tệp Git.
