# Logical Clock Simulator

Đây là bài lab mô phỏng đồng hồ logic cho môn Hệ thống phân tán. Chương trình chạy ba worker thread `P0`, `P1`, `P2`, mỗi worker sở hữu một Lamport clock và một vector clock kích thước 3. Worker chỉ giao tiếp bằng `queue.Queue`; không có clock dùng chung giữa các worker.

## Yêu cầu

- Python 3.10 trở lên.
- Chương trình và bộ test chỉ dùng thư viện chuẩn Python, không cần cài thêm package.

## Chạy chương trình

Mở terminal tại thư mục `lab_lect3`, rồi chạy:

```powershell
python -m logical_clock_simulator --mode demo --output-dir output-demo
python -m logical_clock_simulator --mode random --steps 30 --seed 42 --output-dir output-random
```

Chế độ `demo` thực hiện sáu sự kiện cố định để kiểm tra từng bước. Chế độ `random` cho mỗi worker thực hiện `--steps` lượt chọn ngẫu nhiên giữa LOCAL, SEND và RECEIVE. RECEIVE khi inbox rỗng chỉ ghi `RECV SKIPPED` và không tăng clock. Khi kết thúc các lượt ngẫu nhiên, worker nhận hết message còn trong inbox rồi dừng.

Chạy `python -m logical_clock_simulator` không có tham số sẽ dùng chế độ `random`, 30 lượt mỗi worker, seed 42, khoảng nghỉ 10 ms giữa các lượt và thư mục `output/`. Dùng `--help` để xem toàn bộ tùy chọn. Seed cố định chuỗi lựa chọn của từng worker; thứ tự chạy giữa các thread và kết quả random có thể khác giữa các lần chạy.

Mỗi lần chạy tạo ba file trong thư mục output đã chọn:

| File | Nội dung |
| --- | --- |
| `events.log` | Log văn bản giống phần hiển thị trên terminal, kèm cảnh báo conflict. |
| `events.jsonl` | Một bản ghi cho mỗi sự kiện, chứa clock trước/sau và timestamp của message. |
| `summary.json` | Số lượng sự kiện, conflict, clock cuối và trạng thái worker. |

Các thư mục output mặc định được Git bỏ qua và có thể tạo lại bằng các lệnh trên.

## Kiến trúc

```text
Main --command--> Queue 0 --> [Worker P0 | L0, V0] --+
     --command--> Queue 1 --> [Worker P1 | L1, V1] --+--events/status--+
     --command--> Queue 2 --> [Worker P2 | L2, V2] --+                |
                                                                  v
Main <---------------------------------------------------- Output queue

Worker Pi --SEND--> Inbox j --RECEIVE--> Worker Pj  (i != j)
                   j = 0, 1, 2
```

Main gửi command qua queue điều khiển tương ứng của từng worker. Khi SEND, worker đặt message vào inbox của worker đích; ví dụ P0 gửi P1 thì ghi vào inbox 1, P1 đọc inbox 1 khi RECEIVE. Event và status đi qua output queue chung về main để ghi log. Mỗi worker tự cập nhật clock riêng; main không sửa clock của worker.

## Quy tắc clock

- LOCAL: `Lamport += 1`, sau đó `V[pid] += 1`.
- SEND: cập nhật như LOCAL một lần; message giữ bản sao Lamport/vector sau cập nhật.
- RECEIVE: lưu vector cục bộ trước khi nhận để kiểm tra quan hệ; sau đó `Lamport = max(local, message) + 1`, merge `max` theo từng thành phần và tăng `V[receiver]` một lần.

Hai vector concurrent khi không vector nào nhỏ hơn hoặc bằng vector kia theo mọi thành phần. Kiểm tra concurrency xảy ra trước merge; nếu kiểm tra sau merge thì conflict sẽ bị che mất.

Ví dụ demo có các trạng thái chính:

```text
[P0] LOCAL EVENT   | Lamport: 1 | Vector: [1, 0, 0]
[P0] SEND MSG to P1 | Lamport: 2 | Vector: [2, 0, 0]
[P1] RECV MSG fr P0 | Lamport: 3 | Vector: [2, 1, 0]
[P2] LOCAL EVENT   | Lamport: 1 | Vector: [0, 0, 1]
[P1] SEND MSG to P2 | Lamport: 4 | Vector: [2, 2, 0]
[P2] CONFLICT DETECTED with P1! Vector [0, 0, 1] || [2, 2, 0]
[P2] RECV MSG fr P1 | Lamport: 5 | Vector: [2, 2, 2]
```

## Kiểm thử

```powershell
python -m unittest discover -s tests -v
```

Bộ test kiểm tra công thức Lamport/vector, bốn quan hệ vector, kết quả demo, phát hiện conflict, nhận message đúng một lần, giải phóng bộ đệm status, dừng worker và xuất log. Chạy random với nhiều seed được kiểm tra theo bất biến clock thay vì một thứ tự thread cố định.

## Đối chiếu yêu cầu bài lab

| Tiêu chí | Phần triển khai |
| --- | --- |
| Lamport clock (25%) | `core.py`: LOCAL/SEND tăng 1; RECEIVE lấy `max` rồi tăng 1. |
| Vector clock (35%) | `core.py`: tăng thành phần cục bộ, gửi bản sao vector, merge từng thành phần khi nhận. |
| Phát hiện concurrency (20%) | `compare_vectors` và `ClockEngine.receive`: so sánh trước merge; `simulator.py` tự ghi cảnh báo. |
| Chất lượng code và log (20%) | Ba worker giao tiếp qua queue, clock độc lập, log văn bản và JSONL, bộ kiểm thử tự động. |

`logical_clock_simulator/` chứa mã nguồn, `tests/` chứa kiểm thử. `cli.py` xử lý tham số dòng lệnh; `__main__.py` cho phép chạy bằng `python -m logical_clock_simulator`.

Giá trị `[2, 2, 0]` ở message P1 -> P2 là chủ ý: SEND là một event nên phải tăng vector của P1 từ `[2, 1, 0]`. Ví dụ log ở slide 54 không thể hiện bước SEND này; mã nguồn áp dụng quy tắc tăng trước khi gửi tại slide 38.

## Trình bày kết quả chạy

Chạy demo rồi mở [trace sáu sự kiện](evidence/events.log), [dữ liệu từng bước](evidence/events.jsonl) và [clock cuối](evidence/summary.json).

1. P0 xử lý LOCAL rồi SEND, nên L=2 và V=[2,0,0].
2. P1 nhận, lấy max(0,2)+1=3 và tăng thành phần 1 sau khi gộp để có [2,1,0].
3. P2 có sự kiện riêng nên V=[0,0,1]. P1 gửi tiếp ở L=4 với [2,2,0].
4. Trước khi nhận, hai vector hơn nhau ở các thành phần khác nhau nên không có thứ tự nhân quả. Chỉ vào dòng CONFLICT. Sau khi gộp và tăng thành phần 2, P2 có [2,2,2] và L=max(1,4)+1=5.

Trong [năm lượt random](evidence/random.json), mỗi worker thử 30 bước. Đối chiếu số SEND với RECEIVE sau khi xả hàng đợi và kiểm tra cả ba worker đã dừng. Thứ tự xen kẽ không cố định.
