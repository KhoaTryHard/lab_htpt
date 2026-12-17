# Trình bày Lab 12 trong khoảng ba phút

Chạy `py -3.12 -m dfs_lab`, để demo chạy hết rồi giải thích theo hai phần
output. Có thể chạy lại bằng cùng lệnh; mỗi lần tự tạo thư mục dữ liệu mới.

## Mở đầu - 20 giây

“Bài em làm theo slide 38-39: một server quản lý VFS và ba client qua TCP.
Dòng ARCH hiện bốn PID khác nhau. Ba DataNode là thư mục lưu chunk mô phỏng.”

## Phần 1 - File Handle và cache, khoảng 80 giây

“LOOKUP tra /docs/file.txt trong VFS để nhận FileHandle. Các RPC tiếp theo dùng
handle đó. OPEN lấy attributes và dữ liệu vào cache riêng của Client 1.”

“Client 2 WRITE mới ghi vào buffer local, server vẫn giữ bản cũ. Dòng CLOSE
xác nhận buffer được flush; sau ACK, dòng WRITE cho thấy mtime server đã đổi.”

“Client 1 vẫn mở file, TTL còn hạn nên có thể đọc bản cũ. Client 3 mở lại sau
khi Client 2 đóng, OPEN luôn kiểm tra attributes nên thấy bản mới dù TTL cũ
chưa hết. Đó là Close-to-Open.”

“Khi TTL ba giây hết, Client 1 GETATTR, so mtime mới với mtime đã cache. Hai
giá trị khác nhau nên hủy cache và tải nội dung mới, đúng dòng mẫu của slide.”

## Phần 2 - Chunk và phục hồi, khoảng 60 giây

“File 390 byte được chia bảy chunk tối đa 64 byte, chunk cuối sáu byte. Ban đầu
mỗi chunk có hai bản ở DataNode 1 và 2, được kiểm tra nội dung trên đĩa.”

“Khi DataNode 2 lỗi, server tự lấy bản sống ở DataNode 1 để sao sang DataNode 3.
Console hiện một chunk đại diện như slide rồi tổng kết Recovered 7/7. Tất cả
chunk đều được kiểm tra đủ hai bản, chi tiết nằm trong trace.”

“Client 3 bỏ cache cũ và tải lại qua TCP, nội dung khớp bản đã ghi. Cuối cùng
ĐẠT xác nhận toàn bộ kiểm chứng thành công và bốn tiến trình đã dừng.”

## Kết thúc - 20 giây

“Bốn mục rubric đã có đủ: FileHandle/VFS 30%, cache/TTL 30%, chunk/recovery 25%,
source và báo cáo 15%. Em nộp thư mục source chạy độc lập, có tests, báo cáo PDF
và trace thực tế.”

## Trả lời ngắn khi được hỏi

- Các số khác slide: handle, timestamp và ID sinh trong lần chạy thật; slide là ví dụ.
- Vì sao 2x: yêu cầu thực hành slide 38 là hai bản sao.
- READ trong TTL có bản cũ: Close-to-Open cho phép stale read khi file vẫn mở; mở lại phải kiểm tra server.
- TTL hết nhưng mtime không đổi: chỉ GETATTR, giữ cache; xem `demo --scenario all`.
- Cần RPC chi tiết: chạy `demo --verbose`; bình thường dùng lệnh mặc định.
- Thiếu replica hoặc lỗi flush: báo lỗi/thiếu replica, giữ dirty buffer; không báo thành công.
