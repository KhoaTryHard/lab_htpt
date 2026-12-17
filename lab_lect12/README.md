# Lab 12 - Distributed File System Simulator

Bài thực hành theo **slide 38-39, trang PDF 44-45**, Python **3.12+**.
Một server và ba client chạy thành bốn tiến trình riêng, liên lạc qua TCP.
Chương trình và tests chỉ dùng thư viện chuẩn.

## 1. Chạy để trình bày

Mở PowerShell trong thư mục `lab_lect12`:

```powershell
py -3.12 -m dfs_lab
```

Linux/macOS hoặc máy đã chọn Python 3.12 dùng `python -m dfs_lab`.
Demo tự chạy khoảng 5-7 giây, không nhập thêm, không cần cài thư viện.
Console khoảng **21 dòng**, giữ năm mẫu trace chính trong slide.
Kết thúc phải có **ĐẠT** và xác nhận dừng server/ba client, đóng cổng TCP.

| Phần output | Giải thích trước giảng viên |
|---|---|
| ARCH, LOOKUP, OPEN | Bốn PID; VFS tra đường dẫn ra FileHandle, Client 1 cache file |
| WRITE buffered, CLOSE, server ACK | Ghi ban đầu ở client; CLOSE mới flush và cập nhật mtime server |
| READ trong TTL, Client 3 OPEN lại | Client 1 còn thấy bản cũ; Client 3 mở lại kiểm tra attributes và thấy bản mới |
| READ sau TTL | GETATTR thấy mtime khác, hủy cache và tải dữ liệu mới |
| Chunk và recovery | File 390 byte chia 7 chunk tối đa 64 byte; node 2 lỗi thì sao từ node 1 sang node 3 |
| Recovered 7/7, fresh READ | Mọi chunk có hai replica được kiểm tra; đọc mới khớp dữ liệu đã ghi |

Console hiện một chunk phục hồi đại diện theo slide, rồi tổng kết tất cả chunk.
Mỗi replica đều được kiểm tra trên đĩa; chi tiết có trong trace JSONL.
FileHandle, mtime và chunk ID lấy từ trạng thái thật, khác số minh họa là hợp lệ.
`[HDFS_MASTER]` là vai trò trong cùng tiến trình server.

[Lời trình bày khoảng ba phút](docs/presentation.md) ·
[Output mẫu thực tế](docs/evidence/demo/console.txt) ·
[Báo cáo PDF](output/pdf/lab12-design-report.pdf)

## 2. Nộp bài

Nộp nguyên thư mục **`output/submission/lab_lect12`** đã chuẩn bị và kiểm chứng.
Mở terminal trong thư mục đó, chạy đúng lệnh ở mục 1. Có thể chuyển cả thư mục
sang máy khác. Không cần ZIP, venv hoặc cài package để chạy.

Bộ nộp gồm source, tests, tools, README, báo cáo, lời trình bày, trace mẫu,
snapshot trước/sau lỗi, kết quả kiểm chứng và `SHA256SUMS.json`. Dữ liệu chunk
mới được tạo khi chạy demo. Mỗi lần chạy tạo thư mục riêng trong `runs/`.

Output cuối chỉ tới `summary.json` của lần chạy. Trong bản mẫu đóng gói,
đường dẫn `summary.json` tính từ thư mục chứa `console.txt`; `output_dir: "."`
trong summary tính từ thư mục chứa chính file summary.

## 3. Kiểm thử và tạo lại bộ nộp

Chỉ cần các lệnh sau khi sửa source hoặc muốn tạo lại tài liệu:

```powershell
py -3.12 tools/verify.py
py -3.12 -m pip install -r requirements-report.txt
py -3.12 tools/build_report.py
py -3.12 tools/prepare_submission.py
py -3.12 tools/verify_submission.py
```

Kiểm tra định dạng trước khi commit (dependency phát triển được ghim phiên bản):

```powershell
py -3.12 -m pip install -r requirements-dev.txt
py -3.12 -m ruff check dfs_lab tests tools
py -3.12 -m ruff format --check dfs_lab tests tools
```

`verify.py` chạy tests và demo mới. ReportLab chỉ dùng tạo lại PDF; PDF đã có
sẵn. Builder dùng Arial/DejaVu Sans, hỗ trợ `--font-dir <dir>`.
Xuất bộ nộp yêu cầu source khớp hash đã kiểm chứng. Thư mục xuất cần chưa tồn
tại; dùng `--output-dir output/submission/<ten-moi>/lab_lect12` nếu đã có bản cũ,
rồi truyền cùng đường dẫn cho `verify_submission.py --submission <dir>`.

Xác minh bỏ qua `runs/` và cache sinh ra khi chạy, vẫn kiểm tra hash mọi file
bàn giao. Chứng nhận bộ nộp được tạo mới sau kiểm thử độc lập bằng Python
`-E -S -B`, không phụ thuộc site-packages.

- [Báo cáo thiết kế](docs/design-report.md)
- [Kiểm chứng source](docs/verification.json)
- [Kiểm chứng bộ nộp độc lập](docs/submission-verification.json)
- [Tổng hợp kiểm chứng bản nộp](VERIFY.md)

GitHub Actions kiểm tra Ruff và toàn bộ unittest trên Python 3.12, Windows và
Linux cho các thay đổi Lab 12. Bằng chứng lưu trong Git chỉ có console, summary,
hai snapshot trước/sau lỗi và bốn trace JSONL; chunk, địa chỉ TCP và log tạm
chỉ nằm trong lần chạy thực tế.

## 4. Lệnh bổ sung khi giảng viên hỏi

```powershell
py -3.12 -m unittest discover -s tests -v
py -3.12 -m dfs_lab demo --verbose
py -3.12 -m dfs_lab demo --scenario all
py -3.12 -m dfs_lab demo --quiet
```

`--verbose` hiện RPC hai chiều; `all` thêm các ca mtime không đổi, file không
tồn tại, thiếu node đích và flush lỗi giữ dirty buffer. `--quiet` xuất một JSON.
`--output-dir <dir>` chọn nơi lưu mới/rỗng. Mã thoát: 0 khi đạt, 1 khi lỗi,
130 khi Ctrl+C. Lỗi dừng kịch bản và thu hồi tiến trình.

Để chạy bốn terminal độc lập, dùng cùng cổng 61200:

```powershell
# Terminal 1
py -3.12 -m dfs_lab server --port 61200 --storage-dir runs/manual-01 --verbose
# Terminal 2
py -3.12 -m dfs_lab client --id CLIENT_1 --port 61200 --verbose
# Terminal 3
py -3.12 -m dfs_lab client --id CLIENT_2 --port 61200 --verbose
# Terminal 4
py -3.12 -m dfs_lab client --id CLIENT_3 --port 61200 --verbose
```

Client 1: `lookup /docs/file.txt`, `open /docs/file.txt`, `read`.
Client 2: `open /docs/file.txt`, `write "Noi dung moi"`, `close`.
Client 1: `read` sau ba giây hoặc `close` rồi `open /docs/file.txt` để thấy bản mới.
Client 3: `server-status`, `fail DataNode_2`, `server-status` để xem phục hồi.
`clear-cache` chỉ dùng sau khi đóng file. `exit` dừng client; Ctrl+C dừng server.
Mỗi server mới cần storage-dir mới.

## 5. Giới hạn mô hình

Simulator kết hợp VFS/cache kiểu NFS và replication 2x kiểu HDFS theo đề lab.
DataNode là các thư mục mô phỏng. Server giữ metadata ở RAM, client giữ cache
ở RAM riêng; namespace không khôi phục sau khi restart server. RPC là JSON/TCP,
ghi thay toàn bộ file; commit được tuần tự hóa, lần CLOSE thành công sau cùng
quyết định nội dung. Node lỗi được tiêm bằng FAIL_DATANODE, server tự phục hồi
sau sự kiện đó. Mất ACK ghi có thể có kết quả bất định; client giữ dirty buffer
và không tự retry.
