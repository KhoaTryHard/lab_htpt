# lab_htpt — Thực hành Hệ thống phân tán

Repo tổng hợp các bài thực hành môn Hệ thống phân tán. Mỗi lab có thư mục riêng, tài liệu và cách chạy độc lập. Lịch sử commit của các repo `lab_lect1`, `lab_lect2`, `lab_lect3` được giữ lại khi gom vào repo này.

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

## Tạo lại bộ Group 1

Dùng PowerShell tại gốc repo với Python 3.12, uv, Node.js 20+ và Git. Chỉ đóng gói sau khi đã lưu và kiểm tra các thay đổi của từng lab. Bộ xuất lấy tệp đã được Git quản lý từ thư mục làm việc, bỏ slide và dữ liệu chạy thử. Riêng Lab 12 dùng bản xuất đã xác minh bằng công cụ của chính bài.

```powershell
$stamp = Get-Date -Format yyyyMMdd-HHmmss
$dfs = "lab_lect12/output/submission/$stamp/lab_lect12"
py -3.12 lab_lect12/tools/prepare_submission.py --output-dir $dfs
py -3.12 lab_lect12/tools/verify_submission.py --submission $dfs
py -3.12 group1/package.py --dfs $dfs
```

Nếu thay đổi mã Lab 12, chạy lại kiểm chứng và tạo PDF theo hướng dẫn trong lab trước khi xuất. Lệnh cuối tạo thư mục và ZIP mới trong `../submissions`. Để kiểm tra ZIP, thay đường dẫn ví dụ sau bằng đường dẫn vừa in.

```powershell
py -3.12 group1/verify_archive.py "../submissions/Group1-Attendance-Labs-YYYYMMDD-HHMMSS.zip" "../submissions/check-$stamp.json"
```

Công cụ giải nén vào thư mục tạm, kiểm tra manifest, chạy test và demo riêng từng lab rồi đối chiếu lại nội dung gốc. Lab 01 dùng 24 lượt cho lần chạy nhanh sau giải nén. Báo cáo mẫu có đủ 120 lượt. Kết quả của bản đã bàn giao nằm tại [group1/verification.json](group1/verification.json).

## Tạo lại bộ Group 2

Trên Python 3.12, dùng công cụ từng lab để tạo bản xuất mới đã kiểm chứng cho Lab 08–11 trong bốn thư mục lab_lectN cùng cấp. Chỉ định thư mục cha với `py -3.12 group2/package.py --exports <thu-muc-cha>`. Nếu bỏ tham số này, công cụ lấy bản xuất tại output/submission/group2-final/lab_lectN trong từng lab. Lab 04 và 05 dùng danh sách tệp Git. Chạy `py -3.12 group2/verify_archive.py <duong-dan-zip>` trên ZIP vừa tạo. Công cụ thực thi mã trong ZIP, chỉ dùng với bản do anh tạo và tin cậy.
