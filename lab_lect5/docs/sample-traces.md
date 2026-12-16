# Trace và lời trình bày lab

Chạy đúng một lệnh tại thư mục dự án:

```powershell
python -m twopc demo
```

Ba trace dưới đây lấy từ lần chạy thực tế. Chương trình tự tạo cụm mới cho từng
kịch bản, vì vậy mỗi giao dịch bắt đầu với x=0 và có thể cùng dùng ID 101.
Các node chạy đồng thời; thứ tự P1/P2/P3 có thể khác giữa các lần chạy.
Timestamp chỉ dùng ghép trace trên cùng máy, không tham gia giao thức 2PC.

## 1. Commit thành công

Lời trình bày: “Pha 1 thu đủ ba phiếu COMMIT. Coordinator ghi GLOBAL_COMMIT bền vững rồi phát quyết định ở pha 2. Đủ ba ACK thì kết thúc; dữ liệu lần lượt là 10/20/30.”

```text
[COORD] Tx 101 Bat dau -> Log START_2PC (fsync) -> WAIT
[COORD] Tx 101 PHA 1: Multicast VOTE_REQUEST
[P1] Tx 101 Log VOTE_COMMIT (fsync) -> READY; giu khoa, chua ap dung SET
[P3] Tx 101 Log VOTE_COMMIT (fsync) -> READY; giu khoa, chua ap dung SET
[P2] Tx 101 Log VOTE_COMMIT (fsync) -> READY; giu khoa, chua ap dung SET
[COORD] Tx 101 Nhan VOTE_COMMIT tu P3
[COORD] Tx 101 Nhan VOTE_COMMIT tu P1
[COORD] Tx 101 Nhan VOTE_COMMIT tu P2
[COORD] Tx 101 Log GLOBAL_COMMIT (fsync) -> COMMIT; du 3 phieu COMMIT
[COORD] Tx 101 PHA 2: Multicast GLOBAL_COMMIT
[P1] Tx 101 Log GLOBAL_COMMIT (fsync) -> COMMIT; ap dung SET, giai phong khoa
[P2] Tx 101 Log GLOBAL_COMMIT (fsync) -> COMMIT; ap dung SET, giai phong khoa
[P3] Tx 101 Log GLOBAL_COMMIT (fsync) -> COMMIT; ap dung SET, giai phong khoa
[COORD] Tx 101 Nhan ACK tu P1 (1/3)
[COORD] Tx 101 Nhan ACK tu P2 (2/3)
[COORD] Tx 101 Nhan ACK tu P3 (3/3)
[COORD] Tx 101 Log END_2PC (fsync) -> du 3/3 ACK
[SYSTEM] Tx 101: COMMIT hoan tat | ACK 3/3 | x: P1=10, P2=20, P3=30 | Da giai phong khoa
```

## 2. Abort do xung đột khóa — slide 54

Lời trình bày: “P3 không chuẩn bị được vì xung đột khóa nên ghi VOTE_ABORT. Chỉ cần một phiếu abort, coordinator ghi và phát GLOBAL_ABORT. Mọi cập nhật chờ bị hủy; dữ liệu vẫn là 0/0/0.”

```text
[COORD] Tx 101 Bat dau -> Log START_2PC (fsync) -> WAIT
[COORD] Tx 101 PHA 1: Multicast VOTE_REQUEST
[P3] Tx 101 Xung dot khoa -> VOTE_ABORT
[P1] Tx 101 Log VOTE_COMMIT (fsync) -> READY; giu khoa, chua ap dung SET
[P2] Tx 101 Log VOTE_COMMIT (fsync) -> READY; giu khoa, chua ap dung SET
[P3] Tx 101 Log VOTE_ABORT (fsync) -> ABORT
[COORD] Tx 101 Nhan VOTE_COMMIT tu P1
[COORD] Tx 101 Nhan VOTE_COMMIT tu P2
[COORD] Tx 101 Nhan VOTE_ABORT tu P3
[COORD] Tx 101 Log GLOBAL_ABORT (fsync) -> ABORT; P3 bo phieu ABORT
[COORD] Tx 101 PHA 2: Multicast GLOBAL_ABORT
[P1] Tx 101 Log GLOBAL_ABORT (fsync) -> ABORT; huy cap nhat cho, giai phong khoa
[P3] Tx 101 Log GLOBAL_ABORT (fsync) -> ABORT; huy cap nhat cho, giai phong khoa
[P2] Tx 101 Log GLOBAL_ABORT (fsync) -> ABORT; huy cap nhat cho, giai phong khoa
[COORD] Tx 101 Nhan ACK tu P1 (1/3)
[COORD] Tx 101 Nhan ACK tu P3 (2/3)
[COORD] Tx 101 Nhan ACK tu P2 (3/3)
[COORD] Tx 101 Log END_2PC (fsync) -> du 3/3 ACK
[SYSTEM] Tx 101: ABORT hoan tat | ACK 3/3 | x: P1=0, P2=0, P3=0 | Da giai phong khoa
```

## 3. Crash và recovery — slide 32

Lời trình bày: “Coordinator chết khi các participant đã READY. Các node giữ khóa, chưa áp dụng dữ liệu và không tự abort khi timeout. Khởi động lại bằng WAL cũ thấy START_2PC chưa có quyết định, coordinator ghi GLOBAL_ABORT rồi gửi lại; đủ ACK thì giải phóng khóa.”

```text
[COORD] Tx 101 Bat dau -> Log START_2PC (fsync) -> WAIT
[COORD] Tx 101 PHA 1: Multicast VOTE_REQUEST
[P1] Tx 101 Log VOTE_COMMIT (fsync) -> READY; giu khoa, chua ap dung SET
[P3] Tx 101 Log VOTE_COMMIT (fsync) -> READY; giu khoa, chua ap dung SET
[P2] Tx 101 Log VOTE_COMMIT (fsync) -> READY; giu khoa, chua ap dung SET
[COORD] Tx 101 Nhan VOTE_COMMIT tu P1
[COORD] Tx 101 Nhan VOTE_COMMIT tu P3
[COORD] Tx 101 Nhan VOTE_COMMIT tu P2
[COORD] Tx 101 FAILPOINT before_decision -> tien trinh dung (exit 86)
[SYSTEM] Tx 101 STATUS P1: READY, khoa x=101, GET x=0; COORD da dung
[SYSTEM] Tx 101 STATUS P2: READY, khoa x=101, GET x=0; COORD da dung
[SYSTEM] Tx 101 STATUS P3: READY, khoa x=101, GET x=0; COORD da dung
[SYSTEM] Tx 101 BLOCKING: cac node van READY va giu khoa sau han cho phieu
[SYSTEM] Khoi dong lai COORD, giu nguyen WAL
[COORD] Tx 101 RECOVER WAIT: WAL co START_2PC, chua co quyet dinh
[COORD] Tx 101 Log GLOBAL_ABORT (fsync) -> ABORT; phuc hoi khi chua co quyet dinh
[COORD] Tx 101 RECOVER ABORT: phat lai quyet dinh tu WAL
[COORD] Tx 101 PHA 2: Multicast GLOBAL_ABORT
[P3] Tx 101 Log GLOBAL_ABORT (fsync) -> ABORT; huy cap nhat cho, giai phong khoa
[P2] Tx 101 Log GLOBAL_ABORT (fsync) -> ABORT; huy cap nhat cho, giai phong khoa
[P1] Tx 101 Log GLOBAL_ABORT (fsync) -> ABORT; huy cap nhat cho, giai phong khoa
[COORD] Tx 101 Nhan ACK tu P3 (1/3)
[COORD] Tx 101 Nhan ACK tu P2 (2/3)
[COORD] Tx 101 Nhan ACK tu P1 (3/3)
[COORD] Tx 101 Log END_2PC (fsync) -> du 3/3 ACK
[SYSTEM] Tx 101: ABORT hoan tat | ACK 3/3 | x: P1=0, P2=0, P3=0 | Da giai phong khoa
```

## Cách giải thích WAL và kết quả

- `Log ... (fsync)`: append, flush và fsync hoàn tất trước khi đổi trạng thái hoặc phản hồi.
- `END_2PC`: coordinator đã nhận đủ ba ACK; đây là dấu hoàn tất, không phải pha thứ ba.
- Dòng `[SYSTEM] Tx ... hoan tat`: kết quả STATUS/GET và WAL đã được harness kiểm chứng.
- Trong demo abort, P3 vẫn có xung đột khóa được tiêm từ bên ngoài; “đã giải phóng khóa” nói về khóa của giao dịch.
- `trace.txt` và stdout là bằng chứng trình bày; các file `data/<node>/wal.jsonl` mới được dùng cho recovery.
- Bảng cuối và `results.json` tổng hợp kết quả; `runs/` là dữ liệu phát sinh, không cần đưa vào source nộp.

Nếu được hỏi trường hợp coordinator đã ghi GLOBAL_COMMIT trước crash: recovery
phải phát lại COMMIT. Kịch bản bổ sung `coordinator-commit-crash` đã có trong bộ kiểm thử.
