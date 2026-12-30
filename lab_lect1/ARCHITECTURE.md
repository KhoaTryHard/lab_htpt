# Lab 01 · Đăng ký qua mạng có độ trễ

## Kiến trúc và RTT (40%)

```text
Trình duyệt hoặc Node.js          Proxy :3000               API :3001
        |----- GET /shared/validation.mjs ------------------------>|
        |<----------------- module JS (một lần) -------------------|
 A      |----- POST JSON ------->| chờ RTT/2 --------------------->| kiểm tra
        |<-----------------------| chờ RTT/2 <---------------------| 422/201/409
 B      | kiểm tra bằng JS       |                                 |
        | sai → báo lỗi tại chỗ  |          0 POST                 |
        | hợp lệ → POST JSON --->| chờ RTT/2 --------------------->| kiểm tra lại
        |<-----------------------| chờ RTT/2 <---------------------| quyết định
```

Mỗi lần sửa một lỗi hình thức ở A cần đợi một vòng mạng. B phản hồi ngay sau khi chạy JS. Với k lần nhập sai độc lập, phần chờ mô phỏng tránh được xấp xỉ k × RTT. Tải JS lần đầu có chi phí riêng. Đăng ký hợp lệ và kiểm tra email trùng vẫn cần đi qua mạng. Proxy chỉ trì hoãn POST đăng ký. Xem [số đo median và P95](reports/demo-5/analysis.md) và [trace](reports/benchmark-trace.txt).

## Ranh giới xử lý (35%)

Client gửi `POST /api/register` bằng JSON gồm bốn chuỗi `fullName`, `email`, `password`, `confirmPassword`. Client B kiểm tra định dạng trước khi gửi. Server chuẩn hóa tên và email, kiểm tra mọi trường, kiểm tra email trùng trong RAM và chỉ ghi đăng ký hợp lệ. Phản hồi JSON có các dạng sau.

| HTTP | Kết quả | Client xử lý |
|---|---|---|
| 201 | ok=true, registrationId, message | Hiện mã đăng ký |
| 422 | ok=false, code=VALIDATION_ERROR, errors | Báo lỗi từng trường |
| 409 | ok=false, code=EMAIL_EXISTS, errors.email | Yêu cầu đổi email |
| 400 / 413 | INVALID_JSON / BODY_TOO_LARGE | Kiểm tra JSON hoặc giảm kích thước về tối đa 16 KiB |

## Kiểm tra khi bỏ qua JS (25%)

Một client có thể tự tạo HTTP request. Test `test_forged_validation_flag_cannot_skip_server_checks` gửi trực tiếp JSON có cờ valid=true và mật khẩu xác nhận sai. API phải từ chối với 422, không trả mật khẩu và giữ nguyên số đăng ký. Kiểm tra bằng `uv run pytest -q test/test_server.py`. Chỉ dùng dữ liệu giả trong mô phỏng localhost.

## Trình bày trong hai phút

1. Mở form, chọn RTT 1000 ms và email sai. Ở A, chỉ ra 1 POST và 422.
2. Chuyển B, giữ nguyên dữ liệu. Chỉ ra 0 POST và so sánh thời gian với A.
3. Gửi email mới hai lần để thấy 201 rồi 409. Giải thích vì sao client không quyết định tính duy nhất của email.
4. Chạy test bỏ qua JS và mở bảng benchmark để phân biệt số đo Node.js với thao tác trên web.
