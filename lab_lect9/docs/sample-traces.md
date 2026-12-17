# Lời trình bày Lab Lect09 trong 3-5 phút

## Mở đầu: khoảng 30 giây

“Bài của em có ba tiến trình TCP: Client Alice, KDC và Server Bob. Alice và
Bob có khóa dài hạn riêng với KDC. KDC cấp một khóa phiên K_AB để hai bên dùng
cho Secure RPC. Bài đáp ứng bốn nhóm chấm điểm: xác thực KDC, AES-CBC/HMAC-SHA256,
nonce chống phát lại và tài liệu/cấu trúc code.”

Chạy `python -m secure_rpc_lab` trong Python đã cài requirements. Chỉ đầu dòng
PID để xác nhận ba vai trò là ba tiến trình thật. Dòng INFO giải thích nonce
rút gọn khi hiển thị, giá trị đầy đủ còn trong trace; không đọc từng chữ số.

## Phần 1: KDC và Secure RPC, khoảng 1-2 phút

Output chính có thứ tự sau; nonce/PID được sinh thực tế, không cố định:

```text
[CLIENT] Xin khóa phiên cho Server_Bob | R_A=<nonce rút gọn>.
[KDC] Đã tạo khóa phiên K_AB và Ticket_Bob.
[CLIENT] Đã kiểm tra R_A/Bob và chuyển Ticket_Bob đến server.
[SERVER] Đã giải mã ticket; gửi challenge R_B=<nonce rút gọn>.
[CLIENT] Đã gửi đáp án R_B - 1 (mã hóa bằng K_AB).
[SERVER] Đáp án R_B - 1 hợp lệ; xác thực hai phía hoàn tất.
[CLIENT] Đã thiết lập Secure Channel với Server_Bob.
[CLIENT] Đã gửi Write('Balance', 500) | AES-CBC + HMAC-SHA256.
[SERVER] HMAC-SHA256 hợp lệ; đã giải mã và ghi Balance=500.
[CHECK] Read('Balance') = 500 | revision=1 | ĐẠT.
```

“R_A giúp Alice đối chiếu phản hồi KDC với yêu cầu vừa gửi. Phản hồi được bảo
vệ bằng K_A; ticket được bảo vệ bằng K_B nên Bob giải mã được khóa phiên. Sau
khi nhận ticket, Bob đưa challenge R_B. Alice chứng minh biết K_AB bằng đáp án
R_B trừ một đã mã hóa. Hai bên xác minh xong mới cho phép RPC.

Lệnh Write ghi Balance=500. Payload dùng AES-CBC để giữ bí mật và HMAC-SHA256
để phát hiện sửa đổi. Bob kiểm tra HMAC trước giải mã và thực thi. Phản hồi
cũng được mã hóa/HMAC; client chỉ báo thành công khi kiểm tra được phản hồi.
Read cuối phần xác nhận dữ liệu thực tế trong server là 500, revision=1.”

Không cần mở thêm terminal hoặc chạy lệnh Read riêng trong lúc trình bày.
Luồng này bám trace slide 40; dòng R_B - 1 và Read làm rõ bước xác thực/kết quả.

## Phần 2: toàn vẹn, khoảng 40-60 giây

```text
[CLIENT] Đã gửi Write('Balance', 999) bị sửa 1 bit ciphertext (giữ MAC cũ).
[SERVER] BAD_MAC - từ chối gói bị sửa trước khi thực thi.
[CHECK] Balance=500 | revision trước=1, sau=1 | ĐẠT.
```

“Em sửa một bit ciphertext nhưng giữ nguyên HMAC. Vì HMAC bao phủ metadata,
IV và ciphertext nên phép kiểm tra thất bại. Bob từ chối trước khi thực thi.
Sau đó em đọc qua một phiên hợp lệ: Balance vẫn là 500 và revision từ 1 vẫn
là 1. Vì vậy lệnh ghi bị sửa chưa làm thay đổi dữ liệu.”

## Phần 3: chống phát lại, khoảng 40-60 giây

```text
[CLIENT] Ghi hợp lệ Balance=500 | nonce=<nonce rút gọn> | revision=2.
[CLIENT] Đã phát lại nguyên gói vừa ghi | cùng nonce=<cùng nonce>.
[SERVER] REPLAY - nonce đã dùng, từ chối thực thi lần hai.
[CHECK] Balance=500 | revision trước phát lại=2, sau=2 | ĐẠT.
```

“Đầu phần này có một lần ghi hợp lệ để lấy gói tin cho phép thử. Vì đã ghi
thêm một lần nên revision tăng từ 1 lên 2. Em phát lại nguyên gói vừa được
chấp nhận trên cùng phiên, vì vậy HMAC vẫn đúng nhưng nonce đã dùng. Bob phải
từ chối với REPLAY. Revision trước và sau lần phát lại đều là 2: không có lần
ghi thứ ba. So sánh revision giúp chứng minh chính xác hơn việc chỉ nhìn value
vì cả hai lần gửi cùng muốn ghi 500.”

## Kết thúc: khoảng 20-30 giây

“Ba phần chỉ báo ĐẠT sau khi kiểm tra qua TCP. Dòng cuối xác nhận dừng KDC/Bob
và đóng cổng. Summary và trace là bằng chứng của lần chạy hiện tại. Source,
tests, báo cáo và hướng dẫn chạy đã nằm trong thư mục nộp bài.”

Nếu được hỏi sâu hơn: nonce vẫn là 128 bit; màn hình chỉ viết tắt. Sequence
bổ sung kiểm tra thứ tự. K_AB dùng cho AES, khóa HMAC được dẫn xuất riêng.
Khóa không in ra hoặc nằm trong bộ nộp. Mất ACK sau Write không được tự gửi
lại vì Bob có thể đã ghi. Bảy ca mở rộng dùng `demo --scenario all` khi cần.
