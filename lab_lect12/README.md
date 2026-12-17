# Lab 12 - Distributed File System (NFS/HDFS Protocol) Simulator

Bài thực hành bám **slide 38-39, trang PDF 44-45** của
`Lect12_distributed_file_systems.pdf`. Python **3.12+**, chỉ dùng thư viện chuẩn
cho chương trình và kiểm thử. Server và ba client là **bốn tiến trình khác nhau**;
mọi RPC dữ liệu đi qua TCP localhost.

## Chạy để trình bày

Mở PowerShell tại thư mục `lab_lect12`:

```powershell
python -m dfs_lab
```

Nếu máy có nhiều Python, dùng `py -3.12 -m dfs_lab`. Không cần cài package,
Docker, Hadoop hoặc mở thêm terminal. Demo khoảng 5 giây, tự chọn cổng,
hiện PID và tự đóng cả bốn tiến trình. Output giữ nhãn và cấu trúc trace tiếng
Anh của slide, tiêu đề/kết luận dùng tiếng Việt có dấu.

| Phần trình bày | Bằng chứng trên màn hình |
|---|---|
| File Handle và VFS | LOOKUP `/docs/file.txt`; các client dùng cùng handle |
| Close-to-Open | Client 2 ghi ở cache, CLOSE mới flush; Client 3 mở lại trong TTL vẫn thấy bản mới |
| TTL và mtime | Client 1 còn thấy bản cũ trong TTL; sau 3 giây GETATTR phát hiện mtime mới, hủy cache |
| Replication | File 390 byte chia 7 chunk, mỗi chunk có hai file replica trên đĩa |
| Recovery | DataNode 2 lỗi, tự sao từ DataNode 1 sang DataNode 3; đọc mới khớp SHA-256 |

Kết thúc phải có **ĐẠT** và xác nhận đóng tiến trình/cổng TCP. Trả mã 0 khi đạt,
1 khi lỗi, 130 khi ngắt demo bằng Ctrl+C. Trace mẫu trong slide có số minh họa;
handle và mtime của chương trình được sinh thật, chunk ID cấp từ bộ đếm.
`[HDFS_MASTER]` là vai trò quản lý chunk trong cùng tiến trình server.

## Output và bằng chứng

Mỗi lần demo tạo thư mục mới trong `runs/`, không ghi đè lần trước:

```text
runs/<run-id>/
  console.txt                 Output trình bày
  summary.json                Kết quả, PID, SHA-256 và cleanup
  cluster/
    address.json              Địa chỉ TCP thực tế
    before-failure.json       Vị trí chunk trước lỗi
    after-failure.json        Vị trí chunk sau phục hồi
    final-status.json         Metadata khi server dừng
    trace/*.jsonl             RPC client/server, cache và phục hồi
    storage/DataNode_1/       Các file chunk_N.bin
    storage/DataNode_2/       Node lỗi: file còn trên đĩa nhưng không được sử dụng
    storage/DataNode_3/       Replica mới được phục hồi
```

Xem thêm RPC gửi/nhận trực tiếp trên console:

```powershell
python -m dfs_lab demo --verbose
python -m dfs_lab demo --scenario all
python -m dfs_lab demo --quiet
```

`all` chạy thêm: TTL hết nhưng mtime không đổi chỉ GETATTR; file không tồn tại;
thiếu node đích thì báo under-replicated; CLOSE thiếu replica bị từ chối và giữ
cache bẩn. `--quiet` xuất một JSON. `--output-dir <dir>` cần thư mục mới/rỗng.
Lỗi dừng kịch bản, báo CHƯA ĐẠT và thu hồi tiến trình.

## Kiểm thử, báo cáo và bộ nộp

```powershell
python -m unittest discover -s tests -v
python tools/verify.py
python -m pip install -r requirements-report.txt
python tools/build_report.py
python tools/prepare_submission.py
python tools/verify_submission.py
```

Runtime và tests không cần pip install; ReportLab chỉ dùng tạo lại PDF.
Builder tự tìm Arial trên Windows hoặc DejaVu Sans trên Linux; có thể truyền
`--font-dir <dir>`. PDF hoàn chỉnh đã có sẵn trong bộ nộp.

Nộp nguyên thư mục **`output/submission/lab_lect12`**. Thư mục này có source,
tests, tài liệu, PDF, trace/chunk minh chứng và `SHA256SUMS.json`; không cần ZIP.
Mở terminal trong đó và chạy lại `python -m dfs_lab`. Công cụ xuất yêu cầu source
khớp hash đã kiểm chứng và giữ nguyên bộ nộp cũ; muốn xuất lại dùng
`--output-dir output/submission/<ten-moi>/lab_lect12`.

- [Báo cáo thiết kế](docs/design-report.md)
- [Báo cáo PDF](output/pdf/lab12-design-report.pdf)
- [Lời trình bày 3-5 phút](docs/presentation.md)
- [Output mẫu từ lần chạy thật](docs/evidence/demo/console.txt)
- [Kết quả kiểm chứng source](docs/verification.json)
- [Kết quả kiểm chứng bộ nộp độc lập](docs/submission-verification.json)

## Chạy bốn terminal độc lập

Mở bốn PowerShell cùng tại `lab_lect12`. Terminal 1:

```powershell
python -m dfs_lab server --port 61200 --storage-dir runs/manual-01 --verbose
```

Terminal 2, 3, 4 lần lượt:

```powershell
python -m dfs_lab client --id CLIENT_1 --port 61200 --verbose
python -m dfs_lab client --id CLIENT_2 --port 61200 --verbose
python -m dfs_lab client --id CLIENT_3 --port 61200 --verbose
```

Mỗi client có prompt riêng và giữ cache qua nhiều lệnh. Tại Client 1:

```text
lookup /docs/file.txt
open /docs/file.txt
read
```

Tại Client 2:

```text
open /docs/file.txt
write "Noi dung moi tu CLIENT_2"
close
```

Tại Client 1, `read` trong TTL có thể còn bản cũ; sau 3 giây `read` sẽ kiểm tra
mtime. `close` rồi `open /docs/file.txt` luôn kiểm tra attributes ngay. Tại
Client 3, dùng `server-status`, `fail DataNode_2`, `server-status` để quan sát
khôi phục. Muốn buộc tải file từ server: đóng file, `clear-cache`, rồi mở lại.
`exit` đóng client; Ctrl+C dừng server. Chọn storage-dir mới khi chạy lại server.

## Giới hạn mô hình

Đây là simulator kết hợp VFS/cache kiểu NFS và lưu chunk nhân đôi kiểu HDFS.
FileHandle opaque 64 bit, RPC JSON/TCP, ghi thay toàn bộ file; không triển khai
wire protocol NFS hoặc đầy đủ POSIX. Metadata ở RAM, cache ở RAM từng client;
khởi động server mới tạo namespace mới và cần thư mục lưu trữ mới.
DataNode lỗi được tiêm bằng `FAIL_DATANODE`, phục hồi tự chạy trong server sau
sự kiện đó; không mô phỏng heartbeat. Ghi đồng thời được server tuần tự hóa;
lần CLOSE thành công sau cùng quyết định nội dung. RPC ghi mất kết nối có thể
có kết quả chưa xác định; client giữ dirty buffer và không tự retry.
