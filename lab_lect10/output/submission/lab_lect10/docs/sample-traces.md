# Trình bày Lab 10 trong 3-5 phút

## Mở đầu

"Bài em triển khai theo slide 36-40: một Key Server quản lý cây LKH nhị phân,
các client kết nối TCP, multicast dùng AES-256-GCM và ABAC kiểm tra quyền gửi.
Demo chính có chín tiến trình thật, gồm server và tám client. Đồng hồ demo
phía server cố định 10:00, còn chế độ thủ công dùng giờ thực."

## Cây khóa và Join

Chạy `python -m secure_group_lab`. Chỉ dòng N=8, h=3: "Mỗi client có khóa
lá, hai KEK trung gian và khóa gốc, tổng cộng bốn khóa. Client_3 tạm rời để
ghi một tin trong lúc nó vắng mặt, rồi tham gia lại. Server đổi KEK trên đường
lên gốc và gửi ba block mã hóa cho ba nhánh anh em; người mới được cấp khóa
đường đi bằng kênh bootstrap riêng."

"Client_3 thử giải mã ciphertext trước lần Join này bằng khóa mới và nhận
InvalidTag từ GCM. Đó là bằng chứng nó không đọc được dữ liệu khi chưa tham gia."

## Multicast và Leave

"Server dùng root K_0 dài 256 bit mã hóa một payload bằng AES-GCM, sau đó
fan-out cùng ciphertext tới các client qua TCP. Có ACK giải mã đúng của đủ
tám client."

"Client_7 rời nhóm. Toàn bộ khóa tổ tiên nó biết bị thay. Để bám sáu block
trong slide, em đổi thêm khóa lá Client_8: block đầu cấp khóa lá mới cho 8,
block sau cấp KEK nhánh, hai mức trên mỗi mức có hai block. Tổng cộng sáu
block thật. Biến thể LKH tối giản có thể chỉ cần năm block."

"Client_1 nhận khóa gốc mới và bảy thành viên hợp lệ giải mã tin sau Leave.
Client_7 thử lại bằng snapshot khóa cũ và được cung cấp cả sáu block rekey;
nó vẫn không lấy được root mới và GCM từ chối ciphertext."

## ABAC và kết thúc

"Subject phải còn trong nhóm và có Role=Publisher, Action=MULTICAST, thời
gian phía server từ 08:00:00 đến 18:00:00, tính cả hai đầu. Subscriber, action
sai và Publisher lúc 19:00 đều không làm server phát payload. Client không
tự khai role hoặc đồng hồ để vượt policy."

"Kết quả cuối có ĐẠT, đường dẫn bằng chứng, xác nhận đóng tiến trình/cổng.
Trong báo cáo, O(log N) đo số block rekey, còn fan-out TCP vẫn cần gửi tới
từng người nhận. Source, tests và báo cáo đáp ứng rubric 35/30/25/10."

Console chạy thật được lưu ở `docs/evidence/slide39/console.txt`; packet mã
hóa và ACK ở summary cùng trace từng tiến trình. Không có khóa bí mật trong
các tệp bằng chứng.
