# Lab Lect09 - Secure RPC & KDC Authentication Proxy Simulator

Python **3.12+**. Bài thực hành theo **slide 39-40, trang PDF 45-46** của
`lect09_security_concepts.pdf`; bắt tay Needham-Schroeder theo slide 28, trang 32.
Ba vai trò **Client Alice, KDC và Server Bob** chạy bằng ba tiến trình TCP thật.

## 1. Cài và chạy trình bày

Mở PowerShell trong thư mục `lab_lect9`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m secure_rpc_lab
```

Nếu đã cài dependency trong Python đang dùng, chỉ cần `python -m secure_rpc_lab`.
Linux/macOS dùng `.venv/bin/python` tương ứng. Không cần kích hoạt venv.

Demo tự chạy, tối đa **30 dòng không rỗng**, không cần nhập hoặc mở thêm terminal.
Giữ cùng KDC/Bob cho ba phần; PID thực tế xuất hiện đầu output. Thuật ngữ giữ
theo slide, giải thích bằng tiếng Việt có dấu.

## 2. Ba phần cần giải thích trước giảng viên

| Phần | Trên màn hình | Điều cần giải thích |
|---|---|---|
| KDC và Secure RPC | Ticket, challenge R_B, đáp án R_B - 1; Write Balance=500 bằng AES-CBC + HMAC-SHA256; Read kiểm tra | Alice nhận K_AB qua KDC; Bob giải mã ticket và xác minh đáp án trước RPC |
| Toàn vẹn | Gói ghi 999 bị sửa ciphertext, giữ MAC cũ; BAD_MAC; Balance=500 và revision 1 → 1 | HMAC sai nên gói bị từ chối trước khi thực thi |
| Chống phát lại | Ghi hợp lệ revision=2; phát lại cùng gói/cùng nonce; REPLAY; revision 2 → 2 | Lần ghi chuẩn bị là hợp lệ; lần phát lại không thực thi thêm |

Nonce trên màn hình chỉ rút gọn **8 ký tự đầu…4 ký tự cuối**. Giá trị thật vẫn
là nonce 128 bit; đầy đủ trong trace. Không có khóa bí mật được in ra. Read kiểm
tra có một dòng riêng, không lặp thông báo HMAC chung. Kết quả gửi/thành công
chỉ in sau hành động tương ứng; lỗi gửi không được báo đã gửi.

Cuối demo có **ĐẠT/CHƯA ĐẠT**, xác nhận dừng KDC/Bob và đóng cổng TCP, cùng
đường dẫn `summary.json`. Trace từng vai trò nằm ở `cluster/trace/` trong cùng
thư mục chạy. UTF-8 được cấu hình cả khi lưu output qua pipe/file trên Windows.

[Lời trình bày 3-5 phút và trace mẫu](docs/sample-traces.md) đi theo đúng ba phần.
[Báo cáo PDF](output/pdf/lab9-design-report.pdf) có bảng đối chiếu rubric
**KDC 35% · AES/HMAC 30% · nonce 25% · tài liệu/cấu trúc 10%**.

## 3. Bộ nộp bài

Nộp thư mục **`output/submission/lab_lect9`**; có source `.py`, tests,
dependency, README, báo cáo, bằng chứng và `SHA256SUMS.json`. Không chứa khóa,
venv, cache, log chạy hoặc PDF nguồn dung lượng lớn. Tạo venv/cài requirements
trong thư mục đó rồi chạy đúng lệnh trình bày ở mục 1. Nộp nguyên thư mục,
không cần ZIP.

Tạo lại bằng chứng, PDF và một thư mục nộp mới:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-report.txt
.\.venv\Scripts\python.exe tools/verify.py
.\.venv\Scripts\python.exe tools/build_report.py
.\.venv\Scripts\python.exe tools/prepare_submission.py --output-dir tmp/submission-check/lab_lect9
```

Kiểm chứng bản tạm trong venv mới, rồi xuất bộ cuối kèm bằng chứng standalone:

```powershell
.\.venv\Scripts\python.exe tools/verify_submission.py --submission tmp/submission-check/lab_lect9
.\.venv\Scripts\python.exe tools/prepare_submission.py
```

Chỉ source khớp hash đã kiểm chứng mới được xuất. Bằng chứng standalone cũ
không khớp sẽ được loại khỏi bộ mới kèm thông báo cần kiểm tra lại.
Thư mục đích phải chưa tồn tại; khi làm lại, dọn bản sinh ra trước đó hoặc
chọn thư mục mới bằng `--output-dir`. Giữ một bộ cuối đã kiểm chứng để nộp.

## 4. Kiểm thử và các lệnh bổ sung

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m secure_rpc_lab demo --scenario slide40
.\.venv\Scripts\python.exe -m secure_rpc_lab demo --scenario all
```

`all` có bảy ca: slide40, integrity, replay, authentication, confidentiality,
expiry và network. Demo mặc định đã đủ ba phần để trình bày. `--quiet` chỉ xuất
một JSON; `--output-dir <thư-mục>` cần thư mục mới/rỗng. Lỗi trả exit code 1,
Ctrl+C trả 130. `Ran 0 tests` không được tính là đạt.

## 5. Chạy ba terminal khi cần giải thích kiến trúc

```powershell
.\.venv\Scripts\python.exe -m secure_rpc_lab init --output-dir runs/manual
```

Sau đó mở ba terminal tại `lab_lect9`:

```powershell
# Terminal 1
.\.venv\Scripts\python.exe -m secure_rpc_lab kdc --config runs/manual/kdc.json
# Terminal 2
.\.venv\Scripts\python.exe -m secure_rpc_lab server --config runs/manual/bob.json
# Terminal 3
.\.venv\Scripts\python.exe -m secure_rpc_lab client --config runs/manual/alice.json
```

Client bắt tay, ghi/đọc Balance=500 rồi kết thúc. Dừng KDC/Bob bằng Ctrl+C.
Alice chỉ được cấu hình K_A, Bob chỉ K_B, KDC có cả hai. Đường dẫn trong JSON
tính từ thư mục cấu hình; đổi cổng phải sửa đồng nhất ở ba file.

## Tài liệu kỹ thuật

- [Thiết kế, giao thức và giới hạn mô hình](docs/design-report.md)
- [Kết quả kiểm chứng source](docs/verification.json)
- [Kết quả kiểm chứng bộ xuất](docs/submission-verification.json)

RPC dùng AES-256-CBC/PKCS#7, IV mới 16 byte và HMAC-SHA256 kiểm tra trước giải
mã. HKDF tách khóa MAC theo mục đích/phiên/chiều. Nonce và sequence được kiểm
tra ở cả hai chiều. Mất ACK sau Write trả WRITE_UNCERTAIN, không tự retry.
Store và cache ở RAM; simulator localhost giả định OS/KDC tin cậy.

Runtime cần cryptography; Ruff chỉ dùng kiểm chứng, ReportLab chỉ dùng tạo PDF.
PDF nhúng Arial/DejaVu Sans, hỗ trợ `--font-dir` khi tạo lại trên máy khác.

## Trình bày giữa kỳ

Mở [trace TCP](docs/demo-output.txt) và [kết quả kiểm tra](docs/verification.json). Chỉ ra ba PID, năm bước cấp vé và thử thách, sau đó so sánh Balance sau RPC hợp lệ với hai lần bị từ chối. Lệnh verify tạo lại trace và thay đường dẫn máy bằng dấu chấm.
