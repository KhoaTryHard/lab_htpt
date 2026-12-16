# Trace và hướng dẫn trình bày Lab 7

Chạy tại thư mục lab: `python -m session_proxy_lab`. Demo tự mở/đóng bốn tiến trình.
Các dòng dưới mô tả giá trị được assertion từ RPC thực tế. Request ID, cổng và
thời gian thay đổi theo lần chạy; trace JSONL vẫn giữ thông tin đầy đủ.

## 1. Read-Your-Writes, đúng tình huống slide 38

```text
[CLIENT] Write W1 (Profile Name = 'Alice') -> Sent to Server S1
[S1] Write ACK | Client V_write updated to (1, 0, 0)
[SYSTEM] Routing Client Read R1 to Server S2... S2 Clock = (0, 0, 0)
[PROXY] Validation Failed! S2 does not dominate Client V_write (1, 0, 0)
[PROXY] Fetching missing Write Set W1 from S1 -> Applying to S2...
[S2] State Updated to (1, 0, 0) | Read R1 Executed -> Returns 'Alice'
[CLIENT] Read-Your-Writes Guarantee Preserved!
PASS | cleanup=True
```

Giải thích: replica S2 chưa có write đã được chính client xác nhận. Proxy phát
hiện clock không đạt V_write, lấy đúng W1 và áp dụng tại S2. Không có đọc cũ thành
công xen giữa. Sau cập nhật, chính S2 trả Alice.

## 2. Monotonic Reads và đối chứng

```text
[MR] S1 -> reader: Alice v2; V_read = (2, 0, 0)
[BASELINE none] S2 -> Alice v1 (du lieu cu)
[PROXY] S2 (1,0,0) < V_read (2,0,0): fetch W2
[MR] S2 -> reader: Alice v2; bao dam khong doc lui
PASS | cleanup=True
```

Giải thích: writer là session khác với reader, nên ví dụ này chứng minh lịch sử
**đọc**. Reader đã thấy v2 không được quay về v1 khi chuyển replica. Session none
là đối chứng cho thấy S2 thực sự cũ trước khi đồng bộ.

## 3. Read phải chờ replication

```text
[WAIT] S2 (0,0,0): read dang cho, chua tra du lieu
[SYSTEM] Cho phep replication W1 tu S1 sang S2
[S2] (1,0,0): tra Alice sau khi du session history
PASS | cleanup=True
```

Harness quan sát sự kiện session_stall và kiểm tra request chưa hoàn tất trong
lúc clock S2 vẫn (0,0,0). Sau đó mới gửi REPLICATE. Read chế độ wait không tự fetch.

## 4. Các câu hỏi thường gặp

- **MR khác RYW?** MR giữ lịch sử đã đọc; RYW giữ các write của chính session đã được ACK.
- **Tại sao hai vector?** Lịch sử đọc và ghi có thể khác nhau; both hợp nhất hai ngưỡng trước khi đọc.
- **Vì sao không chỉ lấy max sequence nhận được?** Write sequence 3 không chứng minh sequence 1/2 đã được áp dụng; cần log liên tục.
- **Version có thay vector không?** Không. Version chỉ chọn value khi hợp nhất; vector kiểm tra đủ write history.
- **Không lấy được write set thì sao?** Hết deadline trả SESSION_NOT_READY, giữ nguyên session history.
- **Có cần Monotonic Writes/Writes-Follow-Reads?** Không nằm trong functional requirements của slide 37; lab triển khai MR và RYW.
- **Xem bằng chứng ở đâu?** Đường dẫn runs được in cuối demo; mở summary.json và trace/PROXY/trace.jsonl của kịch bản.
