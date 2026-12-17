# Lab 12 - Distributed File System Simulator

**Báo cáo thiết kế và kiểm chứng**

Học phần INT1405 - Distributed Systems. Căn cứ bài giao tại slide 38 và mẫu
console/rubric tại slide 39, trang PDF 44-45 của Lect12_distributed_file_systems.pdf.
Các nguyên lý cache đối chiếu slide 07-08; kiến trúc chunk và recovery đối chiếu
slide 17-20. Yêu cầu thực hành dùng replication 2x, dù phần lý thuyết mô tả HDFS 3x.

## 1. Mục tiêu và đối chiếu tiêu chí

Chương trình mô phỏng truy cập file qua mạng, sự đánh đổi giữa cache và tính
nhất quán, cùng khả năng chịu lỗi lưu trữ. Một lệnh chạy toàn bộ kịch bản;
thành công chỉ được công bố sau khi đối chiếu kết quả RPC và file trên đĩa.

| Hạng mục | Điểm | Hiện thực và minh chứng |
|---|---|---|
| File Handle, RPC, VFS | 30% | Lookup path ra handle ổn định; GETATTR/READ/WRITE qua socket thật; ba client dùng cùng handle |
| Close-to-Open và TTL | 30% | WRITE cục bộ, CLOSE flush; OPEN luôn GETATTR; READ sau TTL so mtime, hủy cache nếu đổi |
| Chunk slicing và recovery | 25% | Chia theo byte; hai replica ở hai thư mục; lỗi node 2 tự sao sang node 3 và kiểm tra SHA-256 |
| Code, tài liệu, thiết kế | 15% | Package có trách nhiệm rõ ràng; 35 tests; README, báo cáo và bằng chứng thực thi |

## 2. Kiến trúc tiến trình

Trình điều phối mở một server và ba client bằng subprocess, mỗi vai trò có PID
khác nhau. Client nhận lệnh điều phối qua stdin nhưng tự mở socket TCP để gửi
RPC đến server. Cache là đối tượng RAM trong mỗi tiến trình client, không được
chia sẻ với client khác hoặc với trình điều phối.

Server gồm VFS/Metadata Manager và HDFS Master mô phỏng. Ba DataNode là ba thư
mục độc lập trên đĩa. Đây là kiến trúc một server, ba client đúng đề; không cần
triển khai cụm Hadoop hoặc DataNode thành các dịch vụ mạng riêng.

Trình điều phối chờ từng tiến trình báo ready, sau đó mới chạy demo. Khi hoàn
thành, lỗi hoặc Ctrl+C, nó đóng client, shutdown server, chờ tiến trình thoát và
kiểm tra địa chỉ TCP không còn lắng nghe. Worker Windows chạy ẩn cửa sổ.

Source tách bộ điều phối Client.execute khỏi thao tác cache, tách hai vòng lặp
CLI và hai phần kịch bản cache/replication. Các script dùng chung bộ chạy tests,
demo kiểm chứng và danh sách bằng chứng được phép xuất. Công cụ xuất kiểm tra
đủ đầu vào trước khi thay bằng chứng cũ, loại chunk mẫu, địa chỉ TCP và snapshot
cuối trùng nội dung. Ruff chuẩn hóa source/tests/tools; GitHub Actions chạy lint,
format check và unittest trên Windows/Linux với Python 3.12.

---

## 3. VFS, File Handle và giao thức

VFS ánh xạ đường dẫn tuyệt đối sang FileHandle và từ handle sang metadata.
Handle opaque 64 bit được sinh bằng secrets, kiểm tra trùng trong namespace.
Nội dung thay đổi không làm đổi handle. Đường dẫn có '..', backslash hoặc không
tuyệt đối bị từ chối. Namespace mẫu có file /docs/file.txt.

Metadata mỗi file gồm handle, path, size, mtime và danh sách chunk. Mỗi chunk có
ID, số byte, SHA-256 và vị trí replica. mtime là số nguyên nanosecond do server
cấp, lấy max(thời gian hiện tại, mtime cũ + 1), bảo đảm ghi liên tiếp vẫn khác.

| RPC | Đầu vào chính | Kết quả |
|---|---|---|
| LOOKUP | path | handle, đường dẫn chuẩn hóa |
| GETATTR | handle | path, size, mtime |
| READ | handle | Base64 dữ liệu và attributes cùng một snapshot |
| WRITE | handle, data_b64 | Attributes mới sau khi ghi đủ hai replica |
| STATUS | Không | Nodes hoạt động, metadata và chunk thiếu replica |
| FAIL_DATANODE | node | Danh sách sửa replica, chunk còn thiếu |

Frame có tiền tố uint32 big-endian và payload JSON UTF-8; request_id nối trace
hai phía. Response có ok cùng result hoặc error.code/error.message. Mỗi RPC
dùng một kết nối, timeout mặc định 5 giây, frame tối đa 4 MiB, file tối đa 1 MiB.
PING/SHUTDOWN phục vụ điều phối. Payload file dùng Base64 để giữ nguyên byte.

## 4. Cache Close-to-Open và TTL

OPEN gửi GETATTR dù TTL cũ còn hiệu lực. Nếu cache chưa có hoặc mtime đổi,
client tải READ. Nội dung và mtime trả từ cùng snapshot trên server, tránh gắn
attributes của phiên bản này cho byte của phiên bản khác.

READ trả cache khi TTL còn hiệu lực. Khi TTL hết, client GETATTR; mtime bằng
nhau thì chỉ làm mới hạn kiểm tra, không tải byte lại. mtime khác thì bỏ cache
cũ và READ lại. TTL mặc định 3 giây, đo bằng monotonic để không bị ảnh hưởng
bởi đồng hồ hệ thống chỉnh lùi hoặc tiến.

WRITE thay bộ đệm local và đánh dấu dirty. READ của chính client thấy bộ đệm
này kể cả TTL hết. CLOSE dirty mới phát RPC WRITE; chỉ đóng và xóa cờ dirty
sau ACK thành công. CLOSE sạch không ghi lên server. Lỗi flush giữ file mở và
giữ buffer dirty để người dùng xử lý; không tự gửi lại ghi có kết quả bất định.

Stale read trong TTL là hành vi được phép. Close-to-Open bảo đảm client mở lại
sau CLOSE thành công nhìn thấy dữ liệu mới, không cung cấp strict POSIX giữa
các reader vẫn đang mở file. Các bước OPEN/WRITE/CLOSE nằm phía client; server
không duy trì bảng open file cho từng client.

---

## 5. Chunk replication và xử lý lỗi

File mẫu ban đầu 291 byte; phiên bản cập nhật UTF-8 390 byte được chia thành
bảy chunk 64 byte, chunk cuối 6 byte. Chia theo byte, ghép lại rồi mới giải mã
UTF-8 nên ký tự nhiều byte nằm qua ranh giới chunk vẫn được giữ nguyên.
64 byte là kích thước mô phỏng để quan sát; lý thuyết HDFS dùng block lớn hơn.

Ban đầu mỗi chunk nằm trên DataNode_1 và DataNode_2. Hai bản có cùng độ dài và
SHA-256. Ghi phiên bản mới tạo chunk mới, ghi vào file tạm, fsync, đổi tên rồi
mới công bố metadata. Ghi lỗi trước công bố sẽ dọn chunk mới và giữ nguyên file
cũ. Server khóa thao tác metadata/đọc/ghi để reader không thấy nửa phiên bản.

FAIL_DATANODE đánh dấu node lỗi, sau đó server tự quét chunk thiếu replica.
Nó chọn bản sống có checksum đúng, sao sang node đích đang hoạt động, đọc kiểm
tra rồi cập nhật vị trí. Chỉ phát sự kiện replica_restored sau khi kiểm tra
thành công. Recovery không sửa mtime vì không thay đổi nội dung logic của file.

Không dùng file còn nằm trong thư mục node lỗi làm nguồn, dù thư mục vật lý vẫn
đọc được trên máy mô phỏng. Nếu chỉ còn một node sống thì báo under-replicated;
WRITE bị từ chối vì không thể đủ 2x. Nếu không còn bản hợp lệ thì READ báo
DATA_UNAVAILABLE. Checksum hỏng được bỏ qua khi chọn replica đọc.

## 6. Kịch bản theo output giảng viên

- Client 1 LOOKUP và OPEN, lấy handle cùng mtime ban đầu.
- Client 3 cache cùng file rồi đóng; Client 2 OPEN, WRITE local và CLOSE flush.
- Client 1 còn TTL đọc bản cũ; Client 3 OPEN lại trong TTL và thấy bản mới.
- Client 1 hết TTL, GETATTR thấy mtime khác, hủy cache và tải phiên bản mới.
- Master chia chunk và xác nhận hai bản trên đĩa; node 2 lỗi, tự phục hồi sang node 3.
- Client 3 xóa cache đã đóng, OPEN tải mới; dữ liệu đọc khớp từng byte với bản ghi.

Console giữ năm mẫu câu trọng tâm của slide 39. Handle và mtime được sinh từ
trạng thái thực tế; chunk ID lấy từ bộ đếm. Server/client có JSONL riêng gồm
request_id, PID, thời gian và kết quả cache/recovery. Console khoảng 21 dòng,
có CLOSE rõ ràng, một chunk phục hồi đại diện và tổng kết đủ 7/7 chunk. Mọi
replica vẫn được kiểm tra trên đĩa; thiếu một replica hoặc một kết quả sửa sẽ
báo lỗi. Console mẫu và snapshot trước/sau lỗi nằm trong docs/evidence/demo;
đường dẫn bản lưu tính từ thư mục chứa bằng chứng để chuyển máy vẫn đọc được.

---

## 7. Kiểm thử và tái lập

Bộ unittest gồm 35 ca: 8 lưu trữ, 7 cache client, 4 giao thức, 8 tích hợp,
6 bộ nộp và 2 CLI. CLI có kiểm tra terminal tương tác đọc tiếng Việt, giữ dirty
buffer khi chưa đóng và worker tiếp tục sau request lỗi.
Unit test TTL dùng đồng hồ điều khiển được để kiểm tra đúng ranh giới; demo
và các test trình bày chờ TTL thật. Server, client unit cache vẫn liên lạc qua TCP.

| Nhóm | Nội dung kiểm chứng |
|---|---|
| VFS và storage | Handle duy nhất/ổn định; byte rỗng, đúng biên, nhiều chunk và UTF-8; replica thật; ghi lỗi rollback |
| Cache | Stale trong TTL; mtime đổi/không đổi; mở lại trong TTL; dirty read; flush lỗi giữ buffer |
| RPC | Frame chia nhỏ; length/JSON/UTF-8 lỗi; Base64 lỗi; timeout và request_id không khớp |
| Tích hợp | Bốn PID, ba cache riêng; ghi đồng thời; trace đúng thứ tự; mất server; lỗi/Ctrl+C cleanup; CLI all |
| Bộ nộp | Chọn đủ file, bỏ chứng nhận cũ; bỏ qua runs/cache; phát hiện source đổi hoặc thêm; recovery đủ từng chunk |
| CLI | Client tương tác ghi/đóng/đọc UTF-8; worker phản hồi lỗi và tiếp tục đến EXIT |

Kiểm chứng source bằng python tools/verify.py. Công cụ chạy tests, demo TCP mới,
lưu output, trace JSONL và snapshot thực tế, đồng thời tính hash từng file source. Không coi
Ran 0 tests hoặc kết quả trước khi sửa source là đạt.

Tạo lại báo cáo bằng python tools/build_report.py; xuất bộ nộp bằng
python tools/prepare_submission.py. Công cụ kiểm tra source còn khớp bản đã
verify. Bộ xuất chứa manifest SHA-256 và được chạy lại với Python -E -S -B để
không dựa vào PYTHONPATH hoặc site-packages cài trên máy phát triển. Bộ nộp chỉ
chứa source, tài liệu, trace JSONL và snapshot cần thiết; chunk nhị phân, địa chỉ
TCP cũ và snapshot cuối trùng nội dung được loại bỏ. Chạy demo sẽ tạo chunk mới.
Chứng nhận bộ nộp chỉ được thêm sau khi kiểm chứng chính bộ xuất đó; manifest
bỏ qua runs/cache sinh ra nhưng vẫn kiểm tra hash file bàn giao.

## 8. Giới hạn và lựa chọn thiết kế

Mô hình kết hợp cache theo NFS và chunk replication theo HDFS theo đề bài;
không hiện thực giao thức NFS chuẩn hoặc toàn bộ API POSIX. Ghi thay toàn bộ
file, server tuần tự hóa commit, lần ghi thành công sau cùng quyết định dữ liệu.
Không triển khai file lock phân tán, random byte-range I/O, WORM hay append pipeline.

Metadata ở RAM và cache ở RAM từng client. File chunk dùng đĩa thật để chứng
minh replication, nhưng không có recovery namespace sau server crash. Server
mới cần thư mục mới. Mô phỏng node lỗi dùng sự kiện điều khiển, không dùng
heartbeat. Cụm chạy localhost, không có xác thực hoặc mã hóa.

## 9. Tài liệu tham chiếu

- Lê Hà Thanh, INT1405, Lecture 12: Distributed File Systems, slide 38-39: đề lab, output và rubric.
- Cùng bài giảng, slide 05, 07-08: FileHandle, cache và Close-to-Open; slide 17-20: master, chunk và replication.
- Tanenbaum và van Steen, Distributed Systems: Principles and Paradigms, 2nd edition, Chapter 11: nền tảng Distributed File Systems.
