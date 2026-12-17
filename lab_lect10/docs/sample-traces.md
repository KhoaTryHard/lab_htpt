# Trình bày Lab 10 trong 2-3 phút

Chạy `python -m secure_group_lab`, rồi giải thích theo ba phần trên màn hình.
Output chạy nhanh; 2-3 phút là thời gian trình bày, không phải thời gian chờ.

## 1. LKH và AES-GCM - khoảng 60 giây

"Lab em có một Key Server và tám client TCP, mỗi vai trò là một tiến trình.
Cây LKH có tám lá, cao ba; mỗi client giữ bốn khóa trên đường từ lá lên gốc.
Giờ demo được cố định 10:00 ở server, nên có thể trình bày vào buổi tối."

"Client_3 tạm rời để ghi một ciphertext khi nó vắng mặt, rồi Join lại.
Server thay khóa từ lá lên gốc và gửi ba block rekey. Sau đó dùng khóa gốc
AES 256 bit mã hóa payload bằng GCM một lần; đủ tám client giải mã đúng
plaintext 'Xin chào nhóm' như dòng GIẢI MÃ trên màn hình."

"Client_7 rời nhóm. Server tạo sáu block mã hóa, thu hồi khóa cũ và cấp root
mới. Client_1 cập nhật khóa thành công; chỉ bảy client còn lại giải mã đúng
tin tiếp theo."

## 2. Hai kiểm chứng bảo mật - khoảng 30 giây

"Client_3 dùng khóa mới thử tin được ghi trước lần Join này, GCM trả
InvalidTag. Client_7 dùng khóa cũ và được cung cấp cả sáu block rekey vẫn
không lấy được root mới, nên không giải mã được tin sau Leave. Hai dòng ĐẠT
được in sau khi chương trình thực sự thử giải mã."

## 3. ABAC và kết quả - khoảng 40 giây

"Server chỉ cho thành viên đang hoạt động có Role=Publisher và
Action=MULTICAST gửi tin từ 08:00:00 đến 18:00:00, tính cả hai đầu.
Client_1 Publisher lúc 10:00 được ALLOW. Subscriber, Action=WRITE và
Publisher lúc 19:00 đều DENY; danh sách tin đã nhận không thay đổi."

"Role và thời gian lấy từ server; client không tự khai để vượt policy.
Cuối cùng chương trình báo ĐẠT và đóng toàn bộ tiến trình/cổng TCP.
Kết quả dễ đọc nằm trong summary.txt, chi tiết nằm trong summary.json."

## Nếu giảng viên hỏi thêm

- **Vì sao Leave sáu block?** Ngoài các KEK tổ tiên, phiên bản này đổi thêm
  khóa lá Client_8. Cả sáu block đều có dữ liệu khóa thật; LKH tối giản có
  thể chỉ cần năm block. Báo cáo có luồng phân phối cụ thể.
- **O(log N) đo gì?** Số block rekey logic. TCP fan-out gửi tới từng người
  nhận vẫn O(N). Join gom mảng có tổng cặp khóa O(log² N).
- **Có mã hóa thật không?** AES-256-GCM bằng thư viện cryptography. Hai ca
  bảo mật thử bằng keyring thật trong client và nhận InvalidTag.
- **Bộ nộp gồm gì?** Source, tests, README, báo cáo PDF, lời trình bày và
  bằng chứng chạy. Lệnh chạy và kiểm thử nằm ngay đầu README.
