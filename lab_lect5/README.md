# Lab 5: 2PC Simulator

Mô phỏng Two-Phase Commit bằng **Python 3.11+, bốn tiến trình và TCP socket thật**.
Mỗi node có WAL riêng, ghi đồng bộ bằng `flush()` và `os.fsync()`, phục hồi giao dịch
và dữ liệu khi khởi động lại. Chỉ dùng thư viện chuẩn Python.

## Trình bày bằng một lệnh

Mở PowerShell tại thư mục chứa README này và chạy:

```powershell
python -m twopc demo
```

Chương trình tự chọn cổng, khởi động 1 coordinator và 3 participant, chạy ba demo
dưới đây rồi đóng toàn bộ tiến trình. Không cần nhập gì hoặc mở thêm terminal.

| Demo | Điểm cần trình bày | Kết quả x tại P1/P2/P3 |
|---|---|---|
| **Commit** | Đủ ba VOTE_COMMIT; coordinator ghi GLOBAL_COMMIT rồi phát quyết định | **10/20/30** |
| **Abort do xung đột khóa** | P3 ghi VOTE_ABORT; một phiếu abort khiến cả cụm abort, theo slide 54 | **0/0/0** |
| **Crash và recovery** | Coordinator chết trước quyết định; các node giữ READY/khóa; restart bằng WAL cũ rồi abort, theo slide 32 | **0/0/0** |

Output dùng tiếng Việt không dấu, giữ các từ khóa giao thức giống slide và đánh
dấu PHA 1/PHA 2. Các dòng `Log ... (fsync)` thể hiện việc ghi bền vững trước chuyển
trạng thái/phản hồi. Trace được ghép theo thời điểm phát sinh trên cùng máy;
thứ tự P1/P2/P3 có thể thay đổi vì các node chạy đồng thời.

Demo recovery in STATUS/GET thực tế để chứng minh participant giữ READY, giữ khóa
và chưa áp dụng dữ liệu khi coordinator chết. Chương trình chỉ báo hoàn tất khi
coordinator nhận đủ **3/3 ACK**, có **END_2PC** trong WAL và dữ liệu/khóa của các
participant đã được kiểm chứng. Lỗi kiểm chứng trả mã thoát khác 0 và in chẩn đoán.

Cuối màn hình có bảng kết quả và một đường dẫn dưới `runs/`. Mỗi lần chạy tạo thư
mục mới chứa `results.json`, cấu hình, WAL riêng từng node, stdout có timestamp,
`SYSTEM.stdout.log` ghi quan sát của harness và `trace.txt` đã ghép theo thời gian.

## Nội dung nộp bài

- [Báo cáo thiết kế](docs/design-report.md): kiến trúc, state machine, WAL, recovery và đối chiếu rubric.
- [Trace và lời trình bày mẫu](docs/sample-traces.md): ba tình huống để trình bày trước giảng viên.
- `twopc/`: source code; `tests/`: bộ kiểm thử; `config.json` và `transaction.json`: mẫu chạy thủ công.
- `pyproject.toml` và `.gitignore`: thông tin gói, cấu hình định dạng và loại trừ dữ liệu phát sinh.

Bộ Group 2 kèm [báo cáo PDF](docs/lab5-design-report.pdf),
[kết quả 10 kịch bản](evidence/results.json) và 12 WAL. Chạy
`python tools/check_evidence.py` để dựng lại trạng thái từ log mẫu.
Mỗi thư mục all-commit, vote-abort và coordinator-wait-crash dưới evidence
chứa trace.txt và data/{COORD,P1,P2,P3}/wal.jsonl. Mở trace song song với
WAL để chỉ ra lúc ghi quyết định và nhận ACK. Giữ bằng chứng tách khỏi runs/.

Tạo lại PDF bằng `python -m pip install -r requirements-report.txt` rồi
`python tools/build_report.py`. Chỉ bước tạo PDF cần ReportLab và font Arial
hoặc DejaVu Sans.

## Kiểm thử và tình huống bổ sung

```powershell
python -m unittest discover -s tests -v
python -m twopc demo --scenario all --quiet
```

Bộ kiểm thử gồm **40 ca**, bao phủ framing TCP, state machine, WAL và phục hồi,
timeout, mất ACK, giao dịch trùng và output CLI. `--scenario all` chạy đủ 10 kịch
bản; `--quiet` chỉ trả JSON. Mỗi kết quả có bằng chứng theo `tx_id`, gồm quyết định,
ACK, dữ liệu committed và khóa của participant.

Có thể chọn riêng `all-commit`, `vote-abort`, `vote-timeout`,
`participant-ready-crash`, `coordinator-wait-crash`, `coordinator-commit-crash`,
`coordinator-partial-crash`, `participant-decision-crash`, `lost-ack` hoặc
`restart-all`. Mặc định nhóm `lab` chạy ba demo chính.

Các lệnh `coordinator`, `participant`, `submit`, `status`, `get` vẫn hỗ trợ chạy
thủ công; dùng `python -m twopc --help` hoặc thêm `--help` vào từng lệnh để xem
tham số. `config.json` đặt địa chỉ COORD/P1/P2/P3, dữ liệu ban đầu và timeout;
đường dẫn dữ liệu tương đối tính từ vị trí file cấu hình. `transaction.json`
chứa SET giá trị 10/20/30 cho ba participant.

Khi kiểm tra recovery, giữ nguyên WAL và cấu hình; bỏ failpoint khỏi lệnh restart.
Giao dịch mới dùng ID mới; gửi lại cùng ID và payload trả kết quả cũ, payload khác
bị từ chối. Hết hạn chờ client không có nghĩa giao dịch đã abort: hỏi lại STATUS.
`--output-dir` phải mới hoặc rỗng để giữ bằng chứng các lần chạy trước.

Kiểm tra code cho môi trường phát triển có Ruff:

```powershell
ruff check twopc tests
ruff format --check twopc tests
```

Mô hình lab là process crash/recovery với ổ đĩa còn dữ liệu, một instance cho mỗi
node và mạng tin cậy. 2PC bảo đảm atomic commit; GET chỉ đọc committed state tại
một node. Participant READY có thể bị chặn cho tới khi coordinator phục hồi.
