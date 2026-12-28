# Lab Lect09: Secure RPC và xác thực KDC

## 1. Mục tiêu và căn cứ

Bài thực hành Secure RPC & KDC Authentication Proxy Simulator theo Lecture 09,
slide 39-40 (trang PDF 45-46), giảng viên Lê Hà Thanh, PTIT, học kỳ 1 năm học
2026-2027. Luồng Needham-Schroeder lấy từ slide 28 (trang 32); nonce và các
thuộc tính secure channel đối chiếu slide 24-25 (trang 27, 29).

Ngôn ngữ Python 3.12, AES qua cryptography. Mục tiêu là ba tiến trình socket,
cấp vé KDC, AES-CBC với khóa phiên, HMAC-SHA256 trên toàn bộ RPC và chặn phát
lại bằng nonce. Các con số trong trace slide là ví dụ; chương trình sinh số mới.

## 2. Kiến trúc và ranh giới tin cậy

Ba vai trò: Alice (client/tiến trình chính), KDC (tiến trình con thứ nhất), Bob
(resource server/tiến trình con thứ hai). Alice nói chuyện KDC qua TCP rồi mở
kết nối TCP riêng đến Bob. Không có proxy thứ tư; từ proxy trong tên bài mô tả
lớp bảo mật RPC. KDC/Bob giữ trạng thái riêng; giao tiếp hoàn toàn qua socket.

Module crypto đảm nhiệm AES/HMAC; protocol đóng frame; config quản lý cấu hình
theo vai trò; services hiện thực KDC/Bob; client thực hiện Alice; model kiểm
tra thời hạn ticket và giữ nonce/store. Server tách xác minh ticket, challenge
và vòng RPC; harness tách khởi động, chờ sẵn sàng và dừng tiến trình. Demo và
scenarios điều phối trình bày, trace ghi theo từng vai trò bằng JSONL. Công cụ
verify, build_report và prepare_submission dùng chung helper trong tools/common.

Khóa dài hạn K_A chỉ cấu hình cho Alice/KDC, K_B cho Bob/KDC. KDC cấp K_AB mới
cho từng yêu cầu. Khóa sinh bằng nguồn ngẫu nhiên mật mã, dài 256 bit; không
hardcode, không commit, không ghi log. Khóa runtime được lưu riêng trong secrets.
Mô hình tin cậy gồm OS, KDC và cryptography; người cùng tài khoản OS vẫn có thể
đọc file khóa. Simulator không thực thi phân quyền OS giữa các vai trò.

## 3. Năm bước Needham-Schroeder

Alice → KDC → Alice (vé cho Bob) → Bob → Alice (thử thách) → Bob (xác nhận). Sau bước 5, Bob mới cho phép gọi RPC trong phiên đã xác thực.

1. Alice gửi KDC (Alice, Bob, R_A), R_A là nonce ngẫu nhiên 128 bit.
2. KDC sinh K_AB và session ID, trả E_KA(R_A, Bob, K_AB, Ticket_Bob), trong đó
   Ticket_Bob = E_KB(K_AB, Alice, Bob, session ID, thời điểm cấp, hết hạn).
3. Alice giải mã, kiểm tra R_A/danh tính và chuyển ticket cùng E_KAB(R_A) tới Bob.
4. Bob xác minh ticket và bằng chứng, gửi E_KAB(R_A, R_B); R_A ràng buộc phản
   hồi với Alice, R_B là challenge ngẫu nhiên 128 bit khác 0.
5. Alice kiểm tra R_A rồi trả E_KAB(R_B - 1). Bob kiểm tra trước khi chuyển
   trạng thái sang established và gửi xác nhận được mã hóa/HMAC cho Alice.

Ký hiệu E trong chương trình là AES-CBC cộng HMAC theo Encrypt-then-MAC. Mọi
thông điệp có ngữ cảnh loại/phiên/chiều; không chỉ mã hóa một con số trần.
KDC reply, ticket, proof, challenge và ACK cũng được bảo vệ toàn vẹn.

Ticket sống 120 giây mặc định; thời điểm cấp tương lai được dung sai tối đa 5
giây nhưng hết hạn không được kéo dài. Bob giữ ticket đã dùng đến hết hạn và
ràng buộc handshake/phiên vào kết nối hiện tại. Ticket bị sửa, sai Bob, sai khóa,
sai nonce/challenge hoặc hết hạn đều không mở kênh. Bổ sung timestamp là biện
pháp Denning-Sacco được nêu trong slide 28, không thay thế nonce của RPC.

## 4. AES-CBC, HMAC và định dạng thông điệp

TCP dùng prefix độ dài 4 byte big-endian rồi JSON UTF-8; frame tối đa 1 MiB.
Vòng đọc xử lý TCP chia nhỏ dữ liệu, EOF, timeout và JSON không hợp lệ. Parser
từ chối tên field trùng, NaN/Infinity và byte UTF-8 lỗi.

Envelope gồm meta, iv, ciphertext, hmac. Meta chứa version=1, type, session_id,
direction, sequence và nonce. IV/ciphertext/HMAC dùng Base64. JSON được chuẩn
hóa bằng sort_keys, không khoảng trắng, UTF-8, không số không hữu hạn.

Payload được padding PKCS#7, mã hóa AES-256-CBC bằng K_AB, IV mới 16 byte mỗi
thông điệp. HKDF-SHA256 dẫn xuất khóa MAC 32 byte từ khóa gốc, gắn với mục đích,
session ID và chiều truyền. HMAC-SHA256 bao phủ meta, IV và ciphertext đã chuẩn
hóa, so sánh bằng compare_digest. Quy trình nhận: kiểm tra hình dạng và HMAC,
kiểm tra ngữ cảnh, giải mã/bỏ padding, xác minh phiên/nonce rồi mới thực thi.

Response và lỗi nghiệp vụ cũng mã hóa/HMAC. Lỗi bảo mật không trả chi tiết
padding/MAC trên wire; server ghi mã lý do vào trace rồi đóng kết nối. PING
chỉ trả readiness/PID, không trả store/khóa, không cung cấp lệnh ghi hay STOP.
Điều phối dừng tiến trình bằng pipe riêng của cha, không bằng RPC công khai.

## 5. Chống phát lại và nghiệp vụ

Mỗi chiều có nonce 128 bit và sequence bắt đầu từ 1. Receiver giữ tập nonce
đã nhận và sequence kế tiếp; check-and-insert dưới lock. Gói có MAC đúng nhưng
nonce cũ vẫn bị REPLAY; nonce mới nhưng sequence sai bị SEQUENCE. Phân biệt
request/response, phiên và chiều truyền ngăn phản chiếu và tráo ngữ cảnh.
Response mang nonce của request trong phần mã hóa để Alice đối chiếu.

Mỗi session chỉ thuộc một kết nối. Bob giữ used-ticket độc lập với vòng đời
kết nối cho đến khi vé hết hạn. Xác thực xong mới được gọi Write/Read; mọi
request không hợp lệ bị từ chối trước khi thay đổi store. Kiểm tra expiration
được lặp lại cho từng RPC. Cache nonce giữ suốt phiên, không tự loại sớm.

Store là dictionary ở RAM, khóa 1-256 byte UTF-8, value JSON tối đa 8192 byte.
Write hợp lệ tăng revision toàn server; Read trả found/value/revision. Key
chưa tồn tại có found=false, revision=0, khác với value=null đã ghi. Khóa store
bảo vệ truy cập đồng thời. Hai frame ghi giống nhau chỉ được thực thi một lần.

Khi đã gửi Write mà thiếu ACK có xác thực, client trả WRITE_UNCERTAIN và không
tự retry. Người gọi mở phiên mới đọc kiểm tra; không tuyên bố ghi thất bại chỉ
vì mất phản hồi. Store và cache không bền vững sau restart; cần bắt tay lại.

## 6. Demo và đối chiếu rubric

Demo một lệnh dùng cùng KDC/Bob cho ba phần: luồng slide 40; sửa ciphertext bị
BAD_MAC; phát lại gói ghi bị REPLAY. Mỗi phần kiểm tra value/revision qua phiên
hợp lệ. Sửa gói không đổi store, phát lại không tạo revision mới. Kết quả chỉ
in sau kiểm chứng; nonce/PID/cổng đều là giá trị thực của lần chạy.

Output mặc định dùng tiếng Việt có dấu, giữ nhãn CLIENT/KDC/SERVER và tên
AES-CBC, HMAC-SHA256 theo slide. Tối đa 30 dòng không rỗng. Phần đầu hiện PID
của ba vai trò; nonce chỉ hiển thị 8 ký tự đầu và 4 ký tự cuối, giá trị đầy đủ
vẫn dùng trong giao thức/trace. Bước Alice gửi R_B - 1 và Bob xác minh được
trình bày riêng. Thông báo đã gửi chỉ xuất sau send thành công; thông báo ghi
thành công chỉ xuất sau phản hồi đã được xác thực. Read kiểm tra có một dòng
kết quả riêng, không lặp thông báo HMAC chung.

Trong phần toàn vẹn, Balance=999 là dữ liệu định ghi của gói bị sửa, còn giá
trị sau kiểm tra vẫn là 500 với revision 1 -> 1. Trong phần replay, một Write
hợp lệ chuẩn bị làm revision tăng lên 2, sau đó phát lại nguyên gói/cùng nonce
trên cùng phiên. Revision 2 -> 2 chứng minh không thực thi thêm. Các con số
được lấy từ phản hồi, không hardcode. CLI và công cụ kiểm chứng dùng UTF-8
kể cả khi stdout/stderr được chuyển qua pipe trên Windows.

| Hạng mục | Trọng số | Bằng chứng nghiệm thu |
|---|---|---|
| KDC handshake và ticket | 35% | Năm bước, challenge, sai khóa/nonce/danh tính, ticket sai/hết hạn |
| AES và HMAC | 30% | AES-CBC, HMAC hai chiều, NIST/RFC vectors, sửa meta/IV/ciphertext/MAC |
| Nonce replay mitigation | 25% | Phát lại, nonce cũ/MAC đúng, sai thứ tự/phiên/chiều, ghi trùng đồng thời |
| Tài liệu và cấu trúc | 10% | Module theo trách nhiệm, README, PDF, trace, source và bộ nộp có hash |

Bộ test còn kiểm tra frame chia nhỏ/quá lớn, JSON lỗi, ngắt handshake, mất ACK,
timeout, failure/Ctrl+C và cổng bận khi khởi động. Harness chờ readiness TCP,
ghi PID thật của ba vai trò, dừng có deadline và kiểm tra không còn listener.
Windows dùng tiến trình ẩn; venv launcher có thể có PID trung gian khác PID
Python được endpoint readiness trả về.

## 7. Tái lập và hồ sơ bàn giao

README cung cấp cách tạo venv, cài requirements và chạy demo/tests/ba terminal.
verify.py tạo bằng chứng mới: số test thực tế (không chấp nhận 0 hoặc skip),
demo mặc định, đủ bảy kịch bản, lint/format/cú pháp, pip check, quét khóa trong
log và SHA-256 của source. Kết quả nằm ở docs/verification.json; log chi tiết
nằm trong runs. Báo cáo không dùng số test của bản source cũ.

prepare_submission.py chỉ xuất danh sách file được cho phép, kiểm tra hash với
bản đã xác minh và tạo SHA256SUMS.json. Bộ nộp có source, tests, dependency,
README, báo cáo và bằng chứng; không có khóa/log/cache/venv/PDF tham khảo lớn.
Bản xuất phải được chạy demo và tests trong một venv mới, bỏ PYTHONPATH ngoài.
PDF nhúng font hỗ trợ tiếng Việt và được kiểm tra từng trang sau khi render.

## 8. Giới hạn mô hình

Đây là bài thực hành trên localhost; không triển khai PKI/TLS, Kerberos AS/TGS,
RBAC, chống DDoS hoặc lưu trữ bền vững. KDC là điểm tin cậy tập trung. Cơ chế
hết hạn giảm rủi ro vé cũ trong mô hình slide, không đưa ra tuyên bố an toàn
trước mọi tình huống lộ khóa/chiếm quyền OS. Các phạm vi này không được slide
39-40 yêu cầu. Điều kiện hoàn thành là kiểm chứng đủ bốn nhóm rubric bằng
source và bằng chứng của đúng phiên bản được lưu trên GitHub.
