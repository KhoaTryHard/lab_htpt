# Lab 7: Client-Centric Session Proxy

Mô phỏng **4 tiến trình thật** bằng Python 3.11+: proxy và ba replica **S1, S2, S3**,
giao tiếp TCP. Proxy theo dõi `V_read`, `V_write`, bảo đảm **Monotonic Reads (MR)**
và **Read-Your-Writes (RYW)** khi client chuyển replica.

Đối chiếu **slide 37–38**, trang PDF **42–43** của `Lect07_consistency_models.pdf`.
Chương trình và kiểm thử chỉ dùng thư viện chuẩn; không cần Docker hoặc cài package.

## Chạy demo bằng một lệnh

Mở PowerShell tại thư mục chứa README này:

```powershell
python -m session_proxy_lab
```

Lệnh tương đương: `python -m session_proxy_lab demo`. Chương trình tự chọn cổng,
mở ba replica và proxy, chạy lần lượt ba demo rồi thu hồi toàn bộ tiến trình.

| Demo mặc định | Điều được kiểm chứng |
|---|---|
| `slide38` | Ghi Alice tại S1; S2 chưa có W1; proxy lấy W1 rồi S2 mới trả Alice |
| `monotonic-reads` | S1 trả v2, S2 chỉ có v1; đối chứng đọc v1, session MR đọc v2 |
| `wait-recovery` | Read bị chặn ở replica cũ; sau replication mới trả kết quả |

Output hiển thị vector, thao tác đồng bộ và PASS/FAIL. Trace demo được dựng từ
kết quả RPC đã kiểm chứng; JSONL riêng từng node ghi lại sự kiện phát sinh thật.
Demo lỗi trả mã thoát khác 0. Tiến trình con chạy ẩn trên Windows.

## Kiểm thử và các kịch bản bổ sung

```powershell
python -m unittest discover -s tests -v
python -m session_proxy_lab demo --scenario all
python -m session_proxy_lab demo --scenario slide38 --quiet
```

`all` chạy 8 kịch bản: `slide38`, `monotonic-reads`, `combined`, `wait-recovery`,
`timeout`, `alternate-source`, `session-isolation`, `background-replication`.
`--quiet` chỉ xuất một JSON; `--output-dir` phải trỏ đến thư mục mới hoặc rỗng.

Mỗi lần chạy tạo thư mục mới trong `runs/` chứa `summary.json`, cấu hình thực tế,
stdout và `trace/<node>/trace.jsonl`. Mỗi kết quả có vector, record, write ID,
nguồn write set và `cleanup_verified`. Log các lần cũ được giữ nguyên.

## Nội dung nộp bài

- `session_proxy_lab/`: source có chú thích; `tests/`: kiểm thử unit và TCP integration.
- [Báo cáo thiết kế](docs/design-report.md): kiến trúc, thuật toán, giới hạn và đối chiếu rubric.
- [Báo cáo PDF](output/pdf/lab7-design-report.pdf).
- [Trace và hướng dẫn trình bày](docs/sample-traces.md).
- [Kết quả kiểm chứng](docs/verification.json): kết quả chạy mới và SHA-256 của source/test.
- `config.json`, `pyproject.toml`: cấu hình mẫu và thông tin package.

`output/lab_lect7-submission.zip` là gói nộp được tạo bằng `python tools/package_submission.py`.
ZIP chứa cùng source, tests, tài liệu, PDF và `SHA256SUMS.json`, không kèm log cũ,
cache hoặc PDF bài giảng. Giải nén vào thư mục mới, vào `lab_lect7/`, rồi chạy demo
và bộ test bằng các lệnh trên. ZIP được tạo trên máy; source và PDF được lưu trên GitHub.

## Chạy thủ công

Mở bốn terminal tại thư mục lab, mỗi terminal chạy một lệnh:

```powershell
python -m session_proxy_lab replica --id S1 --config config.json
python -m session_proxy_lab replica --id S2 --config config.json
python -m session_proxy_lab replica --id S3 --config config.json
python -m session_proxy_lab proxy --config config.json
```

Trong terminal thứ năm:

```powershell
python -m session_proxy_lab session --session alice --guarantees both
python -m session_proxy_lab write --session alice --server S1 --key profile_name --value Alice
python -m session_proxy_lab read --session alice --server S2 --key profile_name
python -m session_proxy_lab status --node S2
python -m session_proxy_lab replicate --server S3
```

Đọc `--help` của từng lệnh để xem tham số. `--value` ghi chuỗi; `--value-json` ghi
giá trị JSON. Mỗi value tối đa 8 KiB. `--request-id` cho phép retry cùng write,
giữ nguyên session, target, key, value. `WRITE_UNCONFIRMED` nghĩa là chưa biết
write đã áp dụng hay chưa; retry cùng ID và target thay vì chuyển sang replica khác.

Dừng từng server bằng `stop --node PROXY`, `stop --node S1`, `stop --node S2`,
`stop --node S3`, hoặc Ctrl+C ở các terminal chạy server.

`config.json` mặc định dùng localhost cổng 57170–57173, replication nền bật và độ
trễ propagation 1 giây. Các thông số có thể điều chỉnh trong config. Để chủ động
quan sát stale replica, đặt `replication: false`; dùng read mặc định `fetch`, hoặc
`--recovery wait` để chờ replica đồng bộ qua lệnh `replicate`. Đường dẫn output
tương đối được tính từ vị trí config. Các chế độ session: `none`, `mr`, `ryw`, `both`.
Một session giữ nguyên chế độ suốt vòng đời; dùng session mới để đổi chế độ.

## Tạo lại PDF và kiểm tra code

```powershell
python -m pip install -r requirements-report.txt
python tools/build_report.py
python tools/package_submission.py
ruff check session_proxy_lab tests tools
ruff format --check session_proxy_lab tests tools
```

Tạo PDF cần Arial (Windows) hoặc DejaVu Sans (Linux); có thể chỉ định `--font-dir`.
Dependency tạo báo cáo tách khỏi chương trình demo.

Mô hình dùng một proxy và ba replica cố định, mạng tin cậy, dữ liệu/session trong
RAM. Restart bắt đầu trạng thái mới; không khởi động lại riêng một node để tiếp
tục cụm cũ. Phiên bản logic do proxy cấp giúp nhiều client ghi cùng key hội tụ;
vector mới là điều kiện kiểm tra MR/RYW. Phần Monotonic Writes, Writes-Follow-Reads,
consensus và durable crash recovery không thuộc yêu cầu triển khai của lab này.
