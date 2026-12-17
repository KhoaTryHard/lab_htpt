# Lời trình bày Lab Lect09

## Mở đầu

“Bài này có ba tiến trình socket: Alice, KDC và Bob. Alice dùng khóa dài hạn
chung với KDC để nhận khóa phiên; Bob nhận cùng khóa phiên qua ticket chỉ Bob
giải mã được. Em dùng AES-CBC và HMAC-SHA256 theo đúng slide.”

Chạy `python -m secure_rpc_lab` trong môi trường đã cài requirements.

## Phần 1: trace slide 40

```text
[CLIENT] Requesting Session Key for Server_Bob from KDC (Nonce R_A = <ngẫu nhiên>)...
[KDC] Ticket_Bob Generated | Session Key K_AB Created.
[CLIENT] Decrypted Response | Ticket_Bob Forwarded to Server_Bob.
[SERVER] Ticket_Bob Decrypted | Nonce Challenge R_B = <ngẫu nhiên> Verified.
[CLIENT] Secure Channel Established with Server_Bob!
[CLIENT] Executing Secure RPC: Write('Balance', 500) | Encrypted Payload + HMAC Sent.
[SERVER] HMAC Verified OK | Decrypted RPC Execution Successful.
[CHECK] Read('Balance') = 500 | revision=1 | DAT
```

“R_A giúp Alice biết phản hồi KDC dành cho yêu cầu mới này. Bob phát R_B và chỉ
cho phép RPC khi Alice trả đúng R_B trừ một. Alice cũng xác minh phản hồi Bob
bằng khóa phiên. Dữ liệu ghi và kết quả trả về đều mã hóa, có HMAC. Lệnh Read
xác nhận Balance=500 trong store của Bob.”

Trace còn một dòng HMAC Verified cho thao tác Read. Các nonce và revision ở
phần sau phụ thuộc các thao tác đã thực hiện; không hardcode từ slide.

## Phần 2: sửa gói tin

“Em đổi một bit ciphertext nhưng giữ nguyên HMAC. Bob phải kiểm tra MAC trước
khi giải mã, từ chối với BAD_MAC. Em mở phiên mới đọc lại và đối chiếu cả value
lẫn revision để chứng minh lệnh bị sửa chưa được thực thi.”

## Phần 3: phát lại

“Em gửi một Write hợp lệ rồi phát lại nguyên gói đó. Lần đầu thành công, lần
hai bị REPLAY vì nonce đã dùng. Revision sau kiểm tra bằng revision của lần
ghi đầu, chứng minh không thực thi lần hai. Sequence bổ sung kiểm tra thứ tự;
nonce vẫn được kiểm tra riêng, kể cả khi kẻ gửi tính được MAC đúng.”

## Kết thúc

“Ba phần chỉ báo DAT sau khi kiểm tra qua TCP. Cuối chương trình có xác nhận
đóng KDC/Bob và cổng mạng, kèm summary.json và trace của từng vai trò. Bộ test
kiểm tra thêm sai khóa/challenge, response bị sửa, hết hạn và lỗi mạng.”

Nếu được hỏi: AES không tự bảo vệ toàn vẹn nên cần HMAC; HMAC dùng khóa dẫn
xuất riêng. Khi mất ACK sau Write, không tự gửi lại vì Bob có thể đã ghi.
Khóa, nonce cache và dữ liệu nghiệp vụ thuộc mô hình simulator localhost;
không tuyên bố đây là Kerberos/TLS triển khai đầy đủ.
