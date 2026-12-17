# Lời trình bày Lab 12 trong 3-5 phút

## Mở đầu - khoảng 30 giây

“Bài của em thực hiện theo slide 38-39. Em dùng Python, một server quản lý VFS
và metadata cùng ba client chạy thành các tiến trình riêng. Dòng ARCH cho thấy
bốn PID. RPC đi qua socket TCP; ba thư mục DataNode chứa các file chunk thật.”

Chạy `python -m dfs_lab`. Nếu cần đọc sâu từng RPC, chạy lại với
`python -m dfs_lab demo --verbose`.

## File Handle và cache - khoảng 90 giây

“Client 1 tra /docs/file.txt qua LOOKUP để nhận FileHandle. Server dùng bảng VFS
để ánh xạ handle đến metadata. Các lần đọc, ghi và GETATTR sử dụng handle này.”

“Client 2 WRITE chỉ sửa cache riêng. Trước CLOSE, mtime phía server vẫn giữ
nguyên. CLOSE gửi WRITE RPC và đợi lưu đủ hai replica; khi đó mtime mới tăng.
Dòng WRITE theo slide được in sau ACK này.”

“Client 1 vẫn mở file và TTL còn hạn nên đọc bản cũ. Client 3 đóng rồi mở lại,
OPEN luôn GETATTR dù TTL chưa hết, nên thấy bản vừa ghi. Đây là Close-to-Open.
Sau khi TTL ba giây của Client 1 hết, GETATTR phát hiện mtime khác, cache bị hủy
và nội dung mới được tải lại. Mô hình cho phép stale read trong TTL.”

## Chunk và recovery - khoảng 60 giây

“File mới có 390 byte, chia bảy chunk 64 byte; chunk cuối sáu byte. Mỗi chunk
có hai file replica ở DataNode 1 và 2. Chương trình đọc file trên đĩa, kiểm tra
kích thước và SHA-256 trước khi báo 2x.”

“Em gây lỗi DataNode 2. Master tự tìm chunk thiếu bản sao, lấy bản ở DataNode 1
để sao sang DataNode 3. Chỉ sau khi đọc lại checksum đúng mới in 2x restored.
Client 3 xóa cache, tải file lại qua TCP và so sánh nội dung sau phục hồi.”

## Kết thúc - khoảng 30 giây

“Kết quả ĐẠT dựa trên dữ liệu và replica đã kiểm chứng. Cả bốn tiến trình tự
dừng và cổng TCP đã đóng. Bộ kiểm thử có 26 ca; báo cáo và trace thực tế đi kèm
bộ nộp. Bốn tiêu chí 30%, 30%, 25%, 15% được đối chiếu trong báo cáo.”

## Khi giảng viên hỏi thêm

- TTL hết nhưng mtime không đổi: chỉ GETATTR, giữ byte cache; xem scenario all.
- Vì sao không dùng replication 3x: đề lab slide 38 yêu cầu 2x.
- DataNode có phải tiến trình riêng: đề cho phép simulated storage directories; chỉ server và ba client là tiến trình mạng.
- Thiếu node đích: báo under-replicated, không in phục hồi thành công.
- Lỗi flush: giữ dirty buffer, không tự retry ghi bất định; lần CLOSE thành công sau cùng thắng khi nhiều writer.
- Handle/timestamp khác slide: slide là ví dụ; các giá trị chương trình sinh và lấy từ RPC thực tế.
