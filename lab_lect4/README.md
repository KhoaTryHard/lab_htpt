# Lab 04: Ring Leader Election

Mô phỏng 5 node P1-P5 bằng 5 thread giao tiếp qua socket TCP trên localhost. Chương trình bầu P5, dừng thread P5, rồi để P1-P4 tự phát hiện timeout và bầu P4 theo Ring Election.

## Chạy chương trình

Yêu cầu Python 3.12. Mô phỏng chỉ dùng thư viện chuẩn, không cần cài package. Mở terminal trong thư mục chứa README và chạy:

```powershell
py -3.12 -m leader_election
```

Trên hệ điều hành khác, dùng `python3.12` thay cho `py -3.12`.

Chương trình in trace ra console, ghi `logs/trace.log` và `logs/trace.jsonl`, rồi tự kết thúc sau khi P4 ổn định liên tục 2 giây. Mã thoát: `0` là PASS, `1` là FAIL, `130` là bị ngắt bằng Ctrl+C. Lần chạy mới ghi đè log trong cùng thư mục.

Demo và stress test tự tìm năm cổng TCP trống liên tiếp. Nếu chỉ định dải đã có người dùng, CLI báo cổng lỗi và dừng. Ví dụ chọn dải bắt đầu từ 56000

```powershell
py -3.12 -m leader_election --base-port 56000 --log-dir logs/demo
```

Thêm `--quiet` để chỉ ghi file log. Dùng `--help` để xem tùy chọn.

## Kết quả cần quan sát

1. Cả 5 node báo `READY`; P1 khởi xướng bầu cử ban đầu.
2. `ELECTION` đi P1-P2-P3-P4-P5-P1, thu đủ ID và chọn P5.
3. `COORDINATOR` đi hết vòng; `BOOTSTRAP_COMPLETE` xác nhận tất cả nhận P5.
4. P5 báo `STOPPED`; hệ thống ghi `CRASH` sau khi thread P5 đã dừng.
5. Node còn lại tự báo `FAILURE_TIMEOUT` do thiếu heartbeat, rồi khởi xướng bầu cử.
6. P4 không gửi được đến P5, báo `BYPASS` và chuyển tiếp tới P1.
7. Các vòng chọn P4, hoàn tất `COORDINATOR`; `PASS` xác nhận P1-P4 đều nhận leader 4.

Nhiều node có thể khởi xướng đồng thời. ID vòng giúp phân biệt các lượt; thứ tự log giữa thread có thể khác theo lần chạy. Đây là Ring nên trace dùng `ELECTION` và `COORDINATOR`; mẫu có `OK` trên slide 33 minh họa Bully.

## File nộp bài

| Thành phần | File/thư mục |
| --- | --- |
| Source Python chạy được | `leader_election/` |
| Console trace từ lần chạy thực tế | `output/trace.log` |
| Báo cáo kiến trúc 2 trang | `output/bao_cao_kien_truc_ring.pdf` |

Bộ nộp gồm ba thành phần trên, README, tests, công cụ và kết quả kiểm tra. `output/trace.log` là bằng chứng đã lưu; chạy chương trình tạo log mới trong `logs/`.

## Kiến trúc

| Module | Trách nhiệm |
| --- | --- |
| `__main__.py` | CLI, tạo Trace và gọi runner |
| `runner.py` | Tạo 5 node, chờ bầu P5, dừng P5 và kiểm tra P4 |
| `node.py` | Thread riêng cho mỗi node, các vòng bầu cử, heartbeat và timeout |
| `protocol.py` | Thông điệp JSON, tích lũy ID, chọn max và thứ tự successor |
| `transport.py` | Socket TCP không chặn, selector, đọc/ghi từng phần và deadline |
| `trace.py` | Ghi sự kiện an toàn giữa thread, đếm thông điệp nhận được |

Node chỉ chia sẻ cấu hình địa chỉ và logger; trạng thái leader và vòng bầu cử nằm riêng. Runner quan sát snapshot để đánh giá, không gán leader cho node. Mỗi lần gửi dùng một kết nối TCP với một frame JSON kết thúc bằng newline, tối đa 8 KiB.

Timer mặc định: heartbeat 0,5 giây; thiếu heartbeat 2 giây thì bầu lại; socket deadline 0,4 giây; watchdog bầu cử 5 giây; giới hạn hội tụ và kiểm tra ổn định là 15 giây sau crash. Timer dùng `time.monotonic()`.

Một vòng với N node sống có N lượt `ELECTION` và N lượt `COORDINATOR`: 10 thông điệp ban đầu, 8 sau khi P5 dừng. Với k vòng độc lập là 2kN lượt nhận thành công, chưa tính heartbeat hoặc gửi thất bại.

Lab giả định membership cố định, P5 crash-stop sau bootstrap và P1-P4 tiếp tục hoạt động/liên lạc. Recovery, thay đổi thành viên và mạng phân hoạch nằm ngoài kịch bản này.

## Kiểm thử và tạo lại báo cáo trong repository

Thư mục bài có `tests/`, `tools/`, template báo cáo và dependency tạo PDF để bảo trì. Chạy:

```powershell
py -3.12 tools/verify.py
py -3.12 tools/stress_demo.py --runs 20 --output logs/stress
py -3.12 -m leader_election --quiet
py -3.12 -m pip install -r requirements-report.txt
py -3.12 tools/build_report.py
```

Verification chạy toàn bộ unittest và lưu kết quả tại `logs/verification/`; stress lưu log từng lượt và summary tại `logs/stress/`. Công cụ tạo báo cáo đọc bằng chứng mới cùng template `docs/bao_cao_kien_truc.md`, xuất PDF đúng 2 trang và sao chép trace sang `output/trace.log`. Cần font Arial hoặc DejaVu Sans; có thể chỉ định `--font-dir`. Thư viện PDF chỉ cần cho việc tạo lại báo cáo.

Kiểm thử bao phủ giao thức, biên cổng, socket thật, bypass P5, các vòng đồng thời, watchdog, frame lỗi/chia nhỏ/quá dài, partial write, trạng thái khỏe, cổng bận, Ctrl+C và chạy lại cùng cổng.

## Tham khảo

- *Lect04: Processes and Coordination*: slide 25-26 về Ring, slide 32-33 về yêu cầu và rubric: thuật toán 40%, phát hiện lỗi 30%, trace 20%, báo cáo 10%.
- Tanenbaum & van Steen, *Distributed Systems: Principles and Paradigms*, 2nd edition: §6.5.1 (Ring), §8.2.4 (phát hiện lỗi), §3.1 (thread), §4.3.1 (socket TCP).
