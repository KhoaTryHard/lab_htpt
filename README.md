# lab_htpt — Thực hành Hệ thống phân tán

Repo tổng hợp các bài thực hành môn Hệ thống phân tán. Mỗi lab có thư mục riêng, tài liệu và cách chạy độc lập. Lịch sử commit của các repo `lab_lect1`, `lab_lect2`, `lab_lect3` được giữ lại khi gom vào repo này.

## Danh sách lab

| Thư mục | Chủ đề | Nội dung hiện có |
| --- | --- | --- |
| [lab_lect1](lab_lect1/README.md) | Latency hiding | Ứng dụng đăng ký client/server, proxy mô phỏng độ trễ, benchmark và báo cáo |
| [lab_lect2](lab_lect2/README.md) | Distributed communication and naming | Mini-DHT theo Chord, registry, messaging client và Docker Compose |
| [lab_lect3](lab_lect3/README.md) | Time and synchronization | Mô phỏng Lamport clock và vector clock |
| [lab_lect4](lab_lect4/README.md) | Processes and coordination | Ring leader election, kiểm thử và báo cáo kiến trúc |
| [lab_lect5](lab_lect5/) | Transactions and fault tolerance | Chỉ có tài liệu PDF; chưa có mã triển khai |
| [lab_lect7](lab_lect7/README.md) | Client-centric consistency | Proxy TCP và 3 replica, Monotonic Reads, Read-Your-Writes, demo và báo cáo |
| [lab_lect8](lab_lect8/README.md) | Gossip và quorum | 5 replica TCP, Gifford voting, Push-Pull hai giây, tombstone, demo và báo cáo |
| [lab_lect9](lab_lect9/README.md) | Security: Secure RPC và KDC | 3 tiến trình TCP, Needham-Schroeder, AES-CBC, HMAC-SHA256, nonce chống phát lại, demo và báo cáo |
| [lab_lect10](lab_lect10/README.md) | Secure Group Multicast và ABAC | LKH nhị phân, 9 tiến trình TCP, AES-256-GCM, ABAC, demo slide 39 và báo cáo |
| [lab_lect11](lab_lect11/README.md) | RESTful Web Service và OpenAPI | FastAPI, CRUD đơn hàng, JWT Bearer, HATEOAS Pay/Cancel/Ship, OpenAPI 3.0.3, demo và báo cáo |
| [lab_lect12](lab_lect12/README.md) | Distributed File Systems | Server và 3 client TCP, FileHandle/VFS, Close-to-Open/TTL, chunk replication 2x, recovery và báo cáo |

Slide bài giảng và sách tham khảo được giữ trong từng thư mục lab. Báo cáo lab 1 nằm ở `lab_lect1/reports/`; báo cáo lab 4 nằm ở `lab_lect4/output/pdf/` và bản nguồn ở `lab_lect4/docs/`.

## Chuẩn bị

- Git để clone repo.
- Node.js 24 LTS và npm cho lab 1; chạy `npm ci` để cài đúng dependency trong lockfile.
- Python 3.12 cho kiểm thử lab 2–4. Lab 2 được thiết kế cho Python 3.11 trở lên; mã mô phỏng của các lab này dùng thư viện chuẩn.
- Docker và Docker Compose nếu chạy demo cụm DHT của lab 2.
- Chromium của Playwright để chạy kiểm thử giao diện lab 1.
- Dependency trong `lab_lect4/requirements-report.txt` chỉ cần khi tạo lại báo cáo PDF; xem README của lab 4 để biết yêu cầu font.

Các lệnh dưới đây dùng PowerShell trên Windows và bắt đầu từ thư mục gốc repo:

```powershell
git clone https://github.com/KhoaTryHard/lab_htpt.git
cd lab_htpt
```

## Chạy và kiểm thử

### Lab 1 — Latency hiding

```powershell
Push-Location lab_lect1
npm ci
npm test
npx playwright install chromium
npm run demo
```

Mở <http://127.0.0.1:3000>. Khi demo đang chạy, mở terminal PowerShell thứ hai tại `lab_lect1` và chạy `npm run test:e2e`. Dừng demo bằng `Ctrl+C`, rồi chạy `Pop-Location` ở terminal đầu để quay về thư mục gốc.

`npm run bench` tạo lại kết quả benchmark và ghi đè báo cáo trong `reports/`; xem [hướng dẫn lab 1](lab_lect1/README.md) trước khi chạy.

### Lab 2 — Mini-DHT

```powershell
Push-Location lab_lect2
$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "src"
    py -3.12 -m unittest discover -s tests -v
} finally {
    $env:PYTHONPATH = $previousPythonPath
    Pop-Location
}
```

Để chạy cụm Docker, vào `lab_lect2`, chạy `docker compose up -d --build` và làm theo [hướng dẫn lab 2](lab_lect2/README.md) để đợi vòng ổn định, tra cứu và gửi tin. Dừng cụm bằng `docker compose down` trong cùng thư mục.

### Lab 3 — Đồng hồ logic

```powershell
Push-Location lab_lect3
py -3.12 -m unittest discover -s tests -v
py -3.12 -m logical_clock_simulator --mode demo --output-dir output-demo
Pop-Location
```

### Lab 4 — Ring leader election

```powershell
Push-Location lab_lect4
py -3.12 -m unittest discover -s tests -v
py -3.12 -m leader_election --base-port 55000 --log-dir logs
Pop-Location
```

Demo dùng cổng localhost 55000–55004 và tự kết thúc sau khi xác minh bầu được P4 khi P5 dừng. Xem [hướng dẫn lab 4](lab_lect4/README.md) để theo dõi trace, chạy stress test và tạo lại báo cáo.

### Lab 5 — Tài liệu

Đọc slide `lab_lect5/Lect05_transactions_and_fault_tolerance.pdf`. Lab này chưa có chương trình hoặc bộ kiểm thử.

### Lab 7 — Client-Centric Session Proxy

```powershell
Push-Location lab_lect7
python -m session_proxy_lab
python -m unittest discover -s tests -v
Pop-Location
```

Demo tự khởi động và đóng bốn tiến trình TCP; chương trình chỉ dùng thư viện chuẩn
Python 3.11+. Xem [hướng dẫn Lab 7](lab_lect7/README.md) để chạy đủ tám kịch bản,
đọc báo cáo thiết kế và tạo gói ZIP nộp bài.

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

### Lab 12 — Distributed File System Simulator

```powershell
Push-Location lab_lect12
python -m dfs_lab
python -m unittest discover -s tests -v
Pop-Location
```

Python 3.12+, chỉ dùng thư viện chuẩn. Demo tự mở server cùng ba client TCP,
trình bày cache Close-to-Open/TTL và khôi phục hai replica chunk khi DataNode lỗi.
Xem [hướng dẫn Lab 12](lab_lect12/README.md) để đọc báo cáo, xem trace và xuất bộ nộp độc lập.

## Kiểm tra đã ghi nhận khi gom repo

Ngày 11/10/2026, các bộ kiểm thử hiện có gồm 2 test lab 1, 15 test lab 2, 10 test lab 3 và 20 test lab 4 đều pass. Lab 2 có thể in lỗi nền `asyncio` và cảnh báo socket chưa đóng trên Python 3.12 dù bộ test kết thúc với `OK`; hiện tượng này đã xuất hiện trước khi gom repo.

## Thêm lab và lưu thay đổi

Thêm lab mới thành thư mục `lab_lect6/`, `lab_lect7/`… cùng README hướng dẫn chạy, rồi cập nhật bảng mục lục ở trên. Các thư mục lab là thư mục thông thường, dùng chung Git ở cấp gốc.

```powershell
git status
git add lab_lect6 README.md
git commit -m "feat: add lab_lect6"
git push origin main
```

Dependency, cache, dữ liệu chạy thử, log và file tạm được bỏ qua bởi `.gitignore` gốc và quy tắc riêng của từng lab. Tài liệu PDF và báo cáo hoàn chỉnh được lưu trong repo.
