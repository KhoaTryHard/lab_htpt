# Lab 7: Client-Centric Session Proxy

Python 3.11+, **4 tiến trình TCP thật**: proxy và ba replica S1/S2/S3.
Thực hiện đúng yêu cầu thực hành **slide 37–38 (trang PDF 42–43)**:
session vectors, Monotonic Reads, Read-Your-Writes, trễ đồng bộ và fetch write set.
Chạy demo và test chỉ cần thư viện chuẩn Python.

## Trình bày bằng một lệnh

Mở terminal tại thư mục này:

```powershell
python -m session_proxy_lab
```

Chương trình tự chọn cổng, mở/đóng cụm và chạy ba phần. Mỗi phần có tiêu đề trước
khi chạy, mục tiêu, vector, kết quả thực đo và PASS/FAIL. Không cần nhập thêm.

| Phần | Điều cần chỉ cho giảng viên |
|---|---|
| **1. RYW, slide 38** | Ghi Alice tại S1; S2 từ (0,0,0) fetch W1, đạt (1,0,0) rồi trả Alice; V_write giữ write đã ACK |
| **2. MR** | Reader đã thấy v2; S2 có v1; đối chứng đọc v1, MR đồng bộ rồi đọc v2. Reader có V_write=(0,0,0) |
| **3. Chờ tại S3** | Trì hoãn propagation 500 ms; read vẫn bị chặn; S3 đồng bộ xong mới trả Alice, có thời gian chờ đo được |

`V_read` là lịch sử đã đọc; `V_write` là lịch sử write đã được ACK. Vector có ba
thành phần theo thứ tự S1/S2/S3. Giải thích dùng tiếng Việt không dấu; bảy bước
RYW giữ tiếng Anh để đối chiếu slide. Cuối demo có bảng kết quả và đường dẫn log.

[Lời trình bày và trace mẫu](docs/sample-traces.md) giải thích ba phần và các câu
hỏi thường gặp. Các dòng trace được dựng từ RPC đã kiểm chứng; JSONL từng node
ghi sự kiện thật. Chỉ báo PASS khi kiểm chứng thành công; lỗi trả mã thoát khác 0.

## Kiểm tra và nộp bài

```powershell
python -m unittest discover -s tests -v
```

Nộp **`output/lab_lect7-submission.zip`**. ZIP chứa source, tests, cấu hình mẫu,
README, [báo cáo thiết kế](docs/design-report.md), [bản PDF](output/pdf/lab7-design-report.pdf),
trace mẫu và kết quả kiểm chứng. Giải nén, vào `lab_lect7/`, chạy lệnh demo ở trên.
ZIP không chứa cache, log cũ hoặc PDF sách/slide; có SHA256SUMS.json để kiểm tra
toàn vẹn. Source và PDF được lưu trên GitHub; ZIP được tạo trên máy.

## Các lệnh bổ sung khi cần

```powershell
python -m session_proxy_lab demo --scenario all
python -m session_proxy_lab demo --scenario slide38 --quiet
```

`all` chạy 8 ca: slide38, monotonic-reads, wait-recovery, combined, timeout,
alternate-source, session-isolation, background-replication. Các ca bổ sung dùng
để kiểm chứng; không cần trình bày hết. `--quiet` chỉ trả JSON; `--output-dir` cần
thư mục mới/rỗng. Mỗi lần chạy lưu bằng chứng mới trong `runs/`, gồm summary.json,
cấu hình, stdout và trace/<node>/trace.jsonl; giữ nguyên các lần chạy cũ.

## Chạy thủ công

Trong bốn terminal riêng, mỗi terminal chạy một lệnh:

```powershell
python -m session_proxy_lab replica --id S1
python -m session_proxy_lab replica --id S2
python -m session_proxy_lab replica --id S3
python -m session_proxy_lab proxy
```

Terminal thứ năm:

```powershell
python -m session_proxy_lab session --session alice --guarantees both
python -m session_proxy_lab write --session alice --server S1 --key profile_name --value Alice
python -m session_proxy_lab read --session alice --server S2 --key profile_name
python -m session_proxy_lab status --node S2
python -m session_proxy_lab replicate --server S3
```

`config.json` mặc định dùng cổng 57170–57173, bật replication nền với trễ 1 giây;
đường dẫn output tương đối tính từ vị trí config. Có thể đặt replication=false
để chủ động quan sát replica cũ. Read dùng fetch mặc định; `--recovery wait` chỉ
chờ replication. Dừng bằng Ctrl+C ở từng terminal hoặc `stop --node <node>`.

Session có chế độ cố định none/mr/ryw/both; dùng session mới nếu đổi chế độ.
`--value` ghi chuỗi; `--value-json` ghi JSON; tối đa 8 KiB/value. Khi WRITE_UNCONFIRMED,
retry cùng `--request-id`, session, target và payload vì write có thể đã áp dụng.
Xem `--help` của mỗi lệnh để biết tham số.

## Tạo lại hồ sơ nộp

```powershell
python -m pip install -r requirements-report.txt
python tools/build_report.py
python tools/package_submission.py
ruff check session_proxy_lab tests tools
ruff format --check session_proxy_lab tests tools
```

PDF cần Arial hoặc DejaVu Sans; công cụ nhận `--font-dir`. Dependency báo cáo tách
khỏi chương trình demo. [Kết quả kiểm chứng](docs/verification.json) lưu số test,
kết quả từng demo, kiểm tra đóng cụm và hash source của bản đã kiểm tra. Log kiểm
chứng đầy đủ của bản nộp nằm tại `runs/final-verification/` trên máy chuẩn bị bài;
chạy lại demo hoặc test để sinh bằng chứng mới.

Mô hình: một proxy, ba replica cố định, peer tin cậy, dữ liệu/session trong RAM.
Restart bắt đầu trạng thái mới; khi chạy lại tạo cả cụm mới. Version logic do proxy
cấp giúp chọn giá trị khi đồng bộ; vector kiểm tra MR/RYW. Monotonic Writes,
Writes-Follow-Reads, consensus và durable crash recovery nằm ngoài đề thực hành.
