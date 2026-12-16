# Trình bày Lab 7 trước giảng viên

Mở terminal tại thư mục lab và chạy **`python -m session_proxy_lab`**. Chương trình
tự chạy ba phần và tự đóng các tiến trình. Thời gian chờ trong ví dụ bên dưới là
minh họa; output đo lại trên mỗi lần chạy. Không cần trình bày tám ca kiểm chứng.

## Mở đầu: kiến trúc và mục tiêu

```text
LAB 7 - CLIENT-CENTRIC SESSION PROXY
CLIENT -> PROXY -> S1 / S2 / S3 | 4 tien trinh TCP
V_read: lich su da doc | V_write: lich su write da duoc ACK
```

**Lời trình bày:** “Bài của em có một proxy và ba replica chạy bằng bốn tiến trình,
giao tiếp TCP. Proxy giữ hai vector riêng cho từng client session. Mỗi vector có
ba thành phần theo thứ tự S1, S2, S3. Trước khi đọc, proxy kiểm tra replica có đủ
lịch sử session hay chưa.”

## Phần 1: Read-Your-Writes, đúng trace slide 38

```text
[CLIENT] Write W1 (Profile Name = 'Alice') -> Sent to Server S1
[S1] Write ACK | Client V_write updated to (1, 0, 0)
[SYSTEM] Routing Client Read R1 to Server S2... S2 Clock = (0, 0, 0)
[PROXY] Validation Failed! S2 Clock (0, 0, 0) < Client V_write (1, 0, 0)
[PROXY] Fetching missing Write Set W1 from S1 -> Applying to S2...
[S2] State Updated to (1, 0, 0) | Read R1 Executed -> Returns 'Alice'
[CLIENT] Read-Your-Writes Guarantee Preserved!
[SESSION] V_read=(1, 0, 0), V_write=(1, 0, 0)
PASS - Doc thay write cua chinh client da duoc ACK.
```

**Lời trình bày:** “Client ghi Alice vào S1 và nhận ACK nên V_write là (1,0,0).
Khi client đọc ở S2, S2 còn (0,0,0) nên chưa đủ lịch sử. Proxy lấy W1 từ S1,
áp dụng tại S2 rồi mới đọc. Chính S2 trả Alice. Sau read thành công, V_read cũng
thành (1,0,0). Đây là Read-Your-Writes.”

## Phần 2: Monotonic Reads và đối chứng

```text
[CLIENT] Doc tai S1 -> 'Alice v2'
[SESSION] V_read=(2, 0, 0), V_write=(0, 0, 0)
[DOI CHUNG] S2 Clock=(1, 0, 0) -> 'Alice v1' (khong bat MR)
[PROXY] S2 Clock=(1, 0, 0) < V_read=(2, 0, 0): cho dong bo
[PROXY] Fetching missing Write Set W2 from S1 -> Applying to S2...
[S2] Clock=(2, 0, 0) -> 'Alice v2'
[SESSION] V_read=(2, 0, 0), V_write=(0, 0, 0)
PASS - Chuyen replica van doc cung gia tri hoac moi hon.
```

**Lời trình bày:** “Reader này khác writer nên V_write vẫn bằng không. Reader
đã đọc v2 tại S1 nên V_read là (2,0,0). S2 mới có v1; session đối chứng đọc được
v1 để chứng minh S2 đang cũ. Với MR, proxy đồng bộ W2 trước khi đọc ở S2, nên
reader vẫn thấy v2. Đây là bảo đảm không đọc lùi so với lịch sử đã quan sát.”

## Phần 3: Trễ propagation và chờ tại S3

```text
[SYSTEM] Giu propagation 500 ms: S3 Clock=(0, 0, 0)
[PROXY] Read tai S3 dang cho | required=(1, 0, 0)
[CHECK] Sau 531 ms: read van chua hoan tat, S3 van chua co write
[SYSTEM] Cho phep replication W1 tu S1 sang S3
[S3] Clock=(1, 0, 0) -> 'Alice' | cho thuc te 563 ms
[CHECK] recovery=wait: proxy khong fetch write set.
[SESSION] V_read=(1, 0, 0), V_write=(1, 0, 0)
PASS - Read chi hoan tat sau khi S3 du lich su session.
```

**Lời trình bày:** “Ở phần này em trì hoãn truyền write sang S3 ít nhất 500 ms.
Read đã bị chặn và vẫn chưa hoàn tất trong lúc S3 còn (0,0,0). Sau đó cho S3
replicate W1 từ S1 qua TCP. S3 đạt (1,0,0) mới trả Alice. Chế độ này chờ
replication, còn hai phần trước là proxy chủ động fetch write set.”

Kết thúc, chỉ bảng **3 PASS** và giải thích cụm đã được đóng. Các giá trị trên
màn hình lấy từ response đã được kiểm chứng; JSONL ghi sự kiện lúc thực thi.
Nếu giảng viên cần bằng chứng, mở summary.json hoặc trace/PROXY/trace.jsonl theo
đường dẫn cuối demo. Lỗi kiểm chứng trả FAIL và mã thoát khác 0.

## Câu hỏi thường gặp

- **MR khác RYW?** MR giữ lịch sử đã đọc; RYW giữ write của chính session đã được ACK.
- **Kiểm tra vector thế nào?** Replica đạt ngưỡng nếu mọi thành phần của clock lớn hơn hoặc bằng thành phần tương ứng của vector yêu cầu.
- **Bật cả MR và RYW?** Ngưỡng là maximum từng thành phần của V_read và V_write; có ca combined trong --scenario all.
- **Nhận write sequence 3 nhưng thiếu 2?** Giữ trong pending; chỉ tăng clock khi áp dụng liên tục đủ tiền nhiệm.
- **Version logic có thay vector không?** Không. Version chọn value khi hợp nhất; vector kiểm tra đủ write history.
- **Không đồng bộ được?** Hết deadline trả SESSION_NOT_READY và giữ nguyên session vector.
- **Có phải làm Monotonic Writes/Writes-Follow-Reads?** Đề thực hành slide 37 chỉ yêu cầu MR và RYW.
- **Nộp gì?** output/lab_lect7-submission.zip có source, tests, cấu hình, README và báo cáo Markdown/PDF; không kèm log cũ.
