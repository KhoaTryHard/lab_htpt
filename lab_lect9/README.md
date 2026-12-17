# Lab Lect09 - Secure RPC & KDC Authentication Proxy Simulator

Python **3.12+**. Ba vai trò chạy trong **ba tiến trình TCP thật**: KDC Daemon,
Client Alice và Secure Resource Server Bob. Yêu cầu gốc: **slide 39-40, trang PDF
45-46** của `lect09_security_concepts.pdf`; bắt tay theo slide 28, trang PDF 32.

## Cài và chạy demo

Mở PowerShell tại `lab_lect9`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m secure_rpc_lab
```

Trên Linux/macOS, dùng Python 3.12+ và `.venv/bin/python` tương ứng.
Không cần kích hoạt venv. Nếu đã dùng Python có dependency, lệnh ngắn là
`python -m secure_rpc_lab`.

Demo tự mở KDC/Bob, Alice là tiến trình chính, tự chọn hai cổng localhost và
chạy ba phần trong cùng cụm:

| Phần | Bằng chứng hiển thị |
|---|---|
| `slide40` | Ticket, challenge `R_B - 1`, kênh bảo mật; `Write('Balance', 500)` và đọc lại |
| `integrity` | Sửa ciphertext nhưng giữ MAC cũ; Bob ghi `BAD_MAC`; value/revision không đổi |
| `replay` | Gửi lại nguyên gói ghi đã được chấp nhận; Bob ghi `REPLAY`; revision không tăng lần hai |

Cuối demo có **DAT/CHUA DAT**, kết quả cleanup và đường dẫn `summary.json`.
Mọi kết quả được kiểm tra qua TCP trước khi hiển thị. Nonce, PID, cổng và thời
gian thay đổi mỗi lần chạy. Trace JSONL nằm trong `runs/<lần-chạy>/cluster/trace/`.
Lỗi trả exit code 1; Ctrl+C trả 130. Tiến trình con và cổng được kiểm tra đóng.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m secure_rpc_lab demo --scenario all
```

`all` gồm bảy ca: slide40, integrity, replay, authentication, confidentiality,
expiry, network. Có thể chọn riêng bằng `--scenario slide40` hoặc tên ca khác.
`demo --quiet` chỉ xuất một JSON. `--output-dir <thư-mục>` cần thư mục mới/rỗng.

Test tích hợp mở KDC/Bob thật và dùng client socket thật; kiểm tra cả nguyên nhân
từ chối và tác động lên dữ liệu. Bộ test có AES-256-CBC vector NIST, HMAC vector
RFC 4231, sửa request/response, nonce trùng dù sequence mới/MAC đúng, phản chiếu,
sai phiên, hết hạn, ghi đồng thời trùng, timeout, mất ACK và cleanup. Không xem
`Ran 0 tests` là đạt. Số test và kết quả thực tế nằm trong `docs/verification.json`.

## Chạy ba terminal độc lập

Sinh khóa và cấu hình một lần, dùng thư mục mới:

```powershell
.\.venv\Scripts\python.exe -m secure_rpc_lab init --output-dir runs/manual
```

Mở ba terminal cùng tại `lab_lect9`, chạy lần lượt:

```powershell
# Terminal 1
.\.venv\Scripts\python.exe -m secure_rpc_lab kdc --config runs/manual/kdc.json
# Terminal 2
.\.venv\Scripts\python.exe -m secure_rpc_lab server --config runs/manual/bob.json
# Terminal 3
.\.venv\Scripts\python.exe -m secure_rpc_lab client --config runs/manual/alice.json
```

Client tự bắt tay, ghi Balance=500, đọc lại và kết thúc. Dừng KDC/Bob bằng Ctrl+C.
Cấu hình Alice chỉ tham chiếu `K_A`, Bob chỉ `K_B`; KDC tham chiếu cả hai. Cổng,
timeout, ticket TTL và thư mục trace nằm trong ba file JSON đã sinh. Đường dẫn
tương đối tính từ thư mục chứa file cấu hình; khi đổi cổng phải sửa đồng nhất.

## Thiết kế bám rubric

- **35% KDC:** năm bước Needham-Schroeder; Alice kiểm tra nonce và Bob; Bob xác
  minh `R_B - 1` rồi mới nhận RPC. Ticket có hạn dùng chống vé cũ theo slide 28.
- **30% AES/HMAC:** AES-256-CBC, PKCS#7, IV ngẫu nhiên 16 byte; HMAC-SHA256 cho
  cả request/response và lỗi nghiệp vụ. Kiểm tra MAC trước giải mã. HKDF tách
  khóa MAC theo mục đích/phiên/chiều; khóa AES của RPC chính là `K_AB`.
- **25% nonce:** nonce 128 bit, cache và sequence từng chiều; ràng buộc phiên,
  kết nối, request/response; cập nhật cache dưới lock. Vé chỉ mở một phiên.
- **10% tài liệu/cấu trúc:** module tách vai trò, báo cáo Markdown/PDF, trace
  trình bày, công cụ kiểm chứng và bộ source độc lập.

`Write` nhận key UTF-8 1-256 byte, value JSON tối đa 8192 byte. `Read` phân biệt
key chưa tồn tại (`found=false`) và giá trị `null` (`found=true`). Lỗi nghiệp vụ
được trả trong kênh đã mã hóa. Mỗi Write hợp lệ tăng revision toàn server.
Frame tối đa 1 MiB, prefix 4 byte big-endian. Timeout socket mặc định 2 giây,
ticket 120 giây; dung sai 5 giây cho thời điểm cấp tương lai, không gia hạn
expiration. Nonce/sequence bị lỗi làm đóng phiên; client phải bắt tay mới.

Mất phản hồi sau khi gửi Write trả **WRITE_UNCERTAIN**: server có thể đã ghi;
không tự retry. Dùng phiên mới để đọc kiểm tra. Store, ticket đã dùng và nonce
cache ở RAM; mở lại tiến trình cần phiên mới. Đây là simulator localhost với
OS/KDC và người dùng máy tin cậy. Cấu hình giới hạn khóa theo vai trò, nhưng
không tạo ranh giới quyền filesystem giữa các tiến trình cùng tài khoản OS.

## Tài liệu và bộ nộp bài

- [Báo cáo thiết kế](docs/design-report.md)
- [Báo cáo PDF](output/pdf/lab9-design-report.pdf)
- [Lời trình bày và trace](docs/sample-traces.md)
- [Bằng chứng kiểm chứng](docs/verification.json)

Tạo lại hồ sơ và xuất một thư mục `lab_lect9` mới:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-report.txt
.\.venv\Scripts\python.exe tools/verify.py
.\.venv\Scripts\python.exe tools/build_report.py
.\.venv\Scripts\python.exe tools/prepare_submission.py
```

Kiểm chứng bản xuất trong bản sao và venv mới (thay đường dẫn bằng kết quả vừa in),
rồi xuất lại để kèm bằng chứng kiểm tra độc lập:

```powershell
.\.venv\Scripts\python.exe tools/verify_submission.py --submission "duong-dan-thu-muc-lab_lect9"
.\.venv\Scripts\python.exe tools/prepare_submission.py
```

Nếu bằng chứng standalone cũ không khớp, công cụ xuất bỏ bằng chứng cũ khỏi
bộ mới và thông báo cần kiểm tra bản xuất; không đưa kết quả cũ vào bộ nộp.

Công cụ xuất kiểm tra source khớp bản đã nghiệm thu, tạo `SHA256SUMS.json` và
in đường dẫn thư mục nộp bài. Thư mục có source `.py`, tests, dependencies,
README, báo cáo, bằng chứng; không chứa khóa, venv, cache, logs hoặc PDF nguồn.
Tạo venv/cài `requirements.txt` trong thư mục đó rồi chạy lại demo và tests.
PDF dùng Arial hoặc DejaVu Sans, hỗ trợ `--font-dir` khi tạo lại trên máy khác.

Dependency runtime chỉ là `cryptography` và dependency bắc cầu của nó.
Ruff chỉ dùng khi kiểm chứng; ReportLab chỉ dùng khi tạo PDF. File slide gốc
được giữ trong Git để đối chiếu, không sửa nội dung.
