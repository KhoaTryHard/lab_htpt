# Lab Lect10 - Secure Group Multicast & ABAC Policy Simulator

Bài thực hành theo **slide 36-40, trang PDF 41-45** của
`lect10_security_mechanisms.pdf`. Python **3.12+**, TCP localhost, AES-256-GCM.
Demo chính chạy một Key Server và tám client bằng **chín tiến trình riêng**.

## 1. Cài và chạy trình bày

Mở PowerShell tại `lab_lect10`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m secure_group_lab
```

Nếu Python hiện tại đã cài dependency: `python -m secure_group_lab`.
Linux/macOS dùng `.venv/bin/python`. Không cần kích hoạt venv.

Demo tự khởi động/đóng các tiến trình, giữ nguyên bảy dòng tiếng Anh của
output slide 39. Join Client_3 có **3 block mã hóa**, Leave Client_7 có **6
block mã hóa thật**. Console có **23 dòng**, chia ba phần để giải thích trong
**2-3 phút**: LKH/AES, hai kiểm chứng bảo mật và ABAC ALLOW/DENY. Dòng GIẢI MÃ
hiển thị đúng plaintext của 8/8 rồi 7/7 client; mỗi ACK được đối chiếu nội dung.
Đồng hồ kiểm thử phía server là **10:00 Asia/Saigon**, để trình bày được cả
buổi tối; phần ngoài giờ chạy một cụm hai thành viên riêng lúc 19:00.

Kết thúc có ĐẠT/CHƯA ĐẠT, đường dẫn **`summary.txt`** dễ đọc, kiểm tra dừng
tiến trình và đóng cổng. Cùng thư mục có `console.txt`, JSON chi tiết
`summary.json` và trace JSONL từng vai trò ở `cluster/trace/`.
Kết quả thất bại trả exit code 1, Ctrl+C trả 130. Mỗi lần chạy dùng thư mục mới;
`--output-dir` không được trỏ vào thư mục đã có.

```powershell
.\.venv\Scripts\python.exe -m secure_group_lab demo --scenario all
.\.venv\Scripts\python.exe -m secure_group_lab demo --quiet --output-dir runs/json-demo
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

`all` bổ sung Join trùng, Leave thành viên đã rời, Publisher bị thu hồi và tái
tham gia. `--quiet` chỉ xuất một JSON. Tên root K_0/K_0_New trong console là
nhãn theo slide; epoch thực tế có trong trace và summary.

## 2. Những điểm giải thích trước giảng viên

| Phần | Điều chứng minh |
|---|---|
| LKH | Cây tám lá h=3; mỗi client giữ bốn khóa; Join ba block, Leave sáu block |
| AES | Root 256 bit mã hóa payload một lần bằng GCM; cùng ciphertext chuyển tới các client qua TCP |
| Join secrecy | Client_3 dùng khóa mới thử ciphertext ghi khi nó vắng mặt: InvalidTag |
| Leave secrecy | Client_7 dùng snapshot khóa cũ và cả sáu block rekey thử ciphertext mới: InvalidTag |
| ABAC | Publisher + Action=MULTICAST + 08:00:00 đến 18:00:00; sai điều kiện không phát tin |

Để Client_3 Join thật sau khi khởi tạo đủ tám người, demo có bước chuẩn bị
Client_3 rời nhóm và ghi một ciphertext khi client này vắng mặt. Bước đó được
in rõ; không dùng một thành viên đã hoạt động để giả lập Join.

**Cách đếm:** Join gom mảng khóa cần cấp cho từng sibling subtree, thành ba
block AES-GCM. Bản tin bootstrap cấp đường khóa cho người mới tính riêng.
Leave đổi thêm khóa lá Client_8, rồi đổi các KEK tổ tiên để có sáu block hữu
ích, đúng output slide. Biến thể tối giản có thể chỉ cần năm block.

O(log N) là số block rekey logic; TCP fan-out tới mọi người nhận có số lần
gửi O(N). Với Join gom mảng, tổng số cặp khóa bên trong block có thể là
O(log² N). Số thực được kiểm tra ở N=8,16,32,64. Cây thưa báo số block thực,
không ép kết quả bằng sáu. Hai tên Forward/Backward Secrecy được trình bày
theo cách slide dùng, đồng thời mô tả rõ chiều thời gian của dữ liệu.

## 3. Bộ nộp và báo cáo

Nộp thư mục **`output/submission/lab_lect10`**. Bộ này có source, tests,
requirements, README riêng, **`BaoCao_Lab10.pdf`** và
**`HUONG_DAN_TRINH_BAY.md`** ngay thư mục gốc; `evidence/` chứa bằng chứng
gọn và `SHA256SUMS.json` ghi hash. Công cụ phát triển được giữ trong workspace.

- [Báo cáo thiết kế](docs/design-report.md)
- [Lời trình bày 2-3 phút](docs/sample-traces.md)
- [Báo cáo PDF](output/pdf/lab10-design-report.pdf)
- [Kết quả kiểm chứng](docs/verification.json)
- [Kết quả dễ đọc](docs/evidence/slide39/summary.txt)
- [Console đã chạy](docs/evidence/slide39/console.txt)
- [Kiểm chứng bộ nộp độc lập](docs/submission-verification.json)

Tạo lại bằng chứng và bộ nộp vào một thư mục mới:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-report.txt
.\.venv\Scripts\python.exe tools/verify.py
.\.venv\Scripts\python.exe tools/build_report.py
.\.venv\Scripts\python.exe tools/prepare_submission.py --output-dir tmp/submission-check/lab_lect10
.\.venv\Scripts\python.exe tools/verify_submission.py --submission tmp/submission-check/lab_lect10
.\.venv\Scripts\python.exe tools/prepare_submission.py --require-verified --output-dir output/submission/lab_lect10
```

Mỗi thư mục xuất phải chưa tồn tại; chọn `--output-dir` khác khi làm lại.
Trình xuất chỉ chấp nhận source và bằng chứng khớp hash đã kiểm chứng.
`verify_submission.py` tạo venv riêng, cài dependency và chạy source trong bộ
xuất. Bằng chứng độc lập chỉ được kèm vào bộ mới khi nội dung vẫn khớp.
Manifest từ chối tệp thừa, thiếu, hash sai và đường dẫn ngoài bộ nộp; được
kiểm tra lại sau khi chạy. Bộ tests công cụ ở `tools/tests` chỉ cần khi phát
triển, đã được chạy cùng lint/format bởi `tools/verify.py`.

## 4. Chạy các terminal độc lập

```powershell
.\.venv\Scripts\python.exe -m secure_group_lab init --output-dir runs/manual --port 56100
.\.venv\Scripts\python.exe -m secure_group_lab server --config runs/manual/server.json
```

Giữ server chạy; mở tám terminal khác tại `lab_lect10`, thay số 1 bằng 1-8:

```powershell
.\.venv\Scripts\python.exe -m secure_group_lab client --config runs/manual/client-1.json
```

Trong terminal client: `status`, `leave`, `join`, `send Xin chào nhóm`, `quit`.
Chỉ Client_1 có role Publisher. Khởi động đủ tám client trước Join/Leave.
Trong Client_3 chạy `leave` rồi `join`; Client_7 chạy `leave`; Client_1 gửi
tin và xem các kết quả ACK. `status` cho biết plaintext đã nhận, số khóa và
fingerprint root, không in khóa. Client tự xử lý rekey trong nền.

Chế độ thủ công dùng **đồng hồ thực phía server**, nên gửi ngoài giờ bị từ
chối theo policy. Nếu cần demo cố định giờ, dùng lệnh mặc định ở mục 1.
Ctrl+C để dừng server và các client. File cấu hình chứa khóa bootstrap riêng
từng client, chỉ phục vụ lab cục bộ; nằm trong `runs/` được Git bỏ qua.

## 5. Giới hạn mô hình

Server và OS được tin cậy. Khóa sinh mới bằng CSPRNG; bootstrap cấp ngoài
băng; tất cả khung TCP sau HELLO được bảo vệ AES-GCM theo khóa riêng từng
client, session và sequence. Không triển khai PKI/TLS hoặc truyền multicast
ở lớp IP: slide yêu cầu client TCP, nên dùng logical multicast qua TCP.

Tất cả trạng thái ở RAM. Nếu ACK rekey lỗi/timeout sau khi đổi khóa, server
khóa chức năng nhóm và yêu cầu khởi động lại để tránh phát tin với trạng thái
khóa chưa đồng bộ. Thành viên offline phải kết nối lại trước thay đổi nhóm.
Mặc định tối đa tám ID cố định; có thể cấu hình cây lũy thừa hai khác khi thử.

## Đối chiếu khi trình bày giữa kỳ

1. Đếm một Key Server và tám client trong kết quả khởi động. Client_3 tham gia nhận khóa theo đường lên gốc. Client_7 rời nhóm khiến server thay khóa trên đường tương ứng.
2. So sánh 3 block Join với 6 block Leave. Khi tăng N từ 8 lên 16, 32, 64, số block Join lần lượt là 3, 4, 5, 6 và Leave là 6, 8, 10, 12. Đây là số block logic. Tổng dữ liệu khóa Join tăng theo bình phương chiều cao cây và số kết nối nhận batch tăng theo số thành viên.
3. Chỉ ra hai dòng InvalidTag và bốn quyết định ABAC. Giữ nguyên giờ 10:00 để so sánh vai trò và hành động, rồi đổi sang 19:00 để cô lập điều kiện thời gian.
