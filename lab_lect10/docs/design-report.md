# Báo cáo Lab 10: Secure Group Multicast & ABAC Policy Simulator

## 1. Căn cứ yêu cầu và ma trận nghiệm thu

Nguồn chính: lect10_security_mechanisms.pdf, slide 36-40, trang PDF 41-45.
Slide 36 xác định mục tiêu; slide 37 yêu cầu server và client TCP; slide 38
mô tả block rekey và policy; slide 39 có output mẫu và checklist bảo mật;
slide 40 yêu cầu source code và design report. Giáo trình là tài liệu nền,
không bổ sung các hệ thống ngoài phạm vi bài thực hành.

| Hạng mục | Điểm | Cách đáp ứng và bằng chứng |
|---|---|---|
| LKH Binary Tree & Rekeying | 35% | Cây nhị phân, Join/Leave thật, ba/sáu block trong demo; tests cây đủ/thưa và N=8,16,32,64 |
| AES Multicast Encryption & Decryption | 30% | AES-256-GCM; ACK giải mã; InvalidTag với khóa sai, sửa packet, Join đọc quá khứ, Leave đọc tương lai |
| ABAC Policy Engine | 25% | Subject hoạt động, Publisher, Action=MULTICAST, giờ server từ 08:00:00 đến 18:00:00; kiểm tra cả các mốc biên |
| Code Structure & Design Report | 10% | Module riêng theo trách nhiệm, CLI, tests, README, báo cáo Markdown/PDF và bộ nộp độc lập có hash |

## 2. Kiến trúc và ranh giới tin cậy

Ứng dụng dùng Python 3.12+, thư viện cryptography. Demo khởi chạy một tiến
trình Key Server và tám tiến trình client bằng multiprocessing spawn. Mọi
Join/Leave/Multicast và ACK đi qua socket TCP localhost. Pipe giữa controller
và từng worker chỉ gửi lệnh điều khiển thử nghiệm và nhận kết quả; không
dùng Pipe để phân phối khóa nhóm giữa server và client.

Server giữ toàn bộ cây và khóa bootstrap từng client; client chỉ giữ khóa lá
và KEK trên đường đến gốc. Role lấy từ cấu hình tin cậy phía server; không lấy
role hay thời gian mà client gửi. Snapshot khóa phục vụ kiểm chứng tồn tại
trong RAM của client, không được trả cho controller và không ghi vào file.

Server và OS được tin cậy. Khóa bootstrap cấp ngoài băng, mỗi client một khóa
256 bit. Khi mở TCP, client gửi Member ID, server tạo challenge session mới;
client chứng minh có khóa bằng HELLO AES-GCM gắn session. Server phản hồi
WELCOME bằng cùng kênh được bảo vệ. Sau đó mọi frame có sequence và chiều
gửi trong authenticated data; phát lại hoặc sai phiên/chiều bị từ chối.

Socket không dùng TLS/PKI. AES-GCM theo PSK bảo vệ kênh cấp khóa và yêu cầu,
còn các block LKH vẫn được mã hóa riêng bằng child KEK như bài yêu cầu.
Mỗi client chỉ biết PSK cá nhân. Client bị thu hồi còn giữ PSK để thử tấn
công nhưng server không cấp khóa đường đi mới nếu chưa Join lại hợp lệ.

## 3. Cây khóa và quy tắc cập nhật

Cây dùng heap index: root 0; con trái 2i+1, con phải 2i+2. Với tám lá, có
15 node, chiều cao ba. Client_j ở lá 6+j, j từ 1 đến 8. Mỗi client giữ bốn
khóa: một khóa lá, hai KEK trung gian và một khóa gốc. Mỗi khóa có node ID
và version. Epoch nhóm tăng sau mỗi thay đổi thành viên.

Sơ đồ cây tám lá (K là node key, C là client):

```text
                     K0
           K1                     K2
      K3        K4           K5        K6
    C1  C2    C3  C4       C5  C6    C7  C8
```

Capacity cố định là lũy thừa hai, ID từ 1 đến capacity; không tự tăng chiều
cao khi cây đầy. Chấp nhận cây thưa, nhóm một người và nhóm rỗng. Join trùng,
Leave không tồn tại, ID ngoài phạm vi và cây đầy được báo lỗi rõ ràng.

### 3.1. Join: ba block mã hóa mảng

Khi Client_3 Join, server tạo khóa lá mới và thay K4, K1, K0. Ba sibling
subtree trên đường này là C4, K3 và K2. Server phát ba ciphertext:

```text
E(K_C4, [K4_new, K1_new, K0_new])
E(K3,   [K1_new, K0_new])
E(K2,   [K0_new])
```

Mỗi E là một envelope AES-256-GCM, không phải một cặp khóa plaintext. Tổng
cộng có ba block chứa sáu cặp Node_ID/New_KEK. Client_3 nhận khóa lá và toàn
đường mới qua kênh bootstrap cá nhân; bản tin cấp khóa này được đếm riêng.
Do server thay root, Client_3 không có khóa để đọc ciphertext thời điểm nó
vắng mặt. Các client cũ chỉ giải mã block thuộc nhánh mình và cập nhật các
khóa tổ tiên. Sau ACK, client loại phiên bản khóa cũ khỏi keyring hoạt động.

### 3.2. Leave: sáu block hữu ích bám output slide

Khi Client_7 Leave, các KEK K6, K2, K0 phải thay vì Client_7 đã biết chúng.
Biến thể của lab đổi thêm khóa lá C8, tạo sáu block theo thứ tự dưới lên:

```text
1. E(K_C8_old, [K_C8_new])
2. E(K_C8_new, [K6_new])
3. E(K5,       [K2_new])
4. E(K6_new,   [K2_new])
5. E(K1,       [K0_new])
6. E(K2_new,   [K0_new])
```

Mỗi block mang dữ liệu cần thiết cho cập nhật đã chọn. Client_7 không biết
khóa lá C8 hay KEK của các nhánh không chứa nó, nên không giải mã được block
nào và không đạt tới root mới. Tất cả bảy client còn lại đạt cùng root.

LKH tối giản cho trường hợp này có thể chỉ cần năm block, bỏ bước xoay khóa
lá C8. Lab chọn biến thể sáu block để đáp ứng d*h=2*3 trong slide 39; báo cáo
không coi sáu là chi phí tối thiểu. Cây thưa bỏ nhánh rỗng, ghi số block thật.

### 3.3. Độ phức tạp và đơn vị đo

Với cây đủ N thành viên, h=log2(N), mỗi client giữ h+1 khóa. Leave theo biến
thể này tạo 2h block; Join trở lại vị trí vừa rời tạo h block cho các nhánh cũ
và một bản tin bootstrap riêng. Tests đo số block thật ở N=8,16,32,64.

| N | h | Join block | Leave block | Khóa/client |
|---|---|---|---|---|
| 8 | 3 | 3 | 6 | 4 |
| 16 | 4 | 4 | 8 | 5 |
| 32 | 5 | 5 | 10 | 6 |
| 64 | 6 | 6 | 12 | 7 |

Join gom mảng cho từng sibling subtree có tổng h(h+1)/2 cặp khóa, tức
O(log² N) byte khóa ở cách đóng gói đã chọn. O(log N) trong console là số
block rekey logic, không tuyên bố byte Join hay số lần gửi TCP đều O(log N).
Một batch chứa các block được fan-out qua TCP tới từng client hoạt động;
số lần gửi vật lý vẫn O(N). Multicast dữ liệu mã hóa một lần rồi gửi cùng
ciphertext, đúng mô hình client TCP trong slide 37.

## 4. Giao thức, mật mã và đồng bộ

Frame có tiền tố độ dài unsigned 32 bit network order, tiếp theo là JSON
UTF-8; giới hạn 2 MiB. Hàm đọc nhận đủ số byte, xử lý việc TCP phân mảnh/gộp.
Socket API có JOIN, LEAVE và MULTICAST; các sự kiện server gồm BOOTSTRAP,
REKEY, MULTICAST, RESULT. Mỗi sự kiện phân phối có ACK ID riêng.

Batch rekey có MSG_TYPE=JOIN/LEAVE, REKEY_NODE_ID=0, epoch, danh sách block.
Mỗi block mã hóa mảng {Node_ID, Version, New_KEK}; authenticated data gồm
purpose, epoch, wrapping_node và wrapping_version. Client tìm khóa bọc trong
keyring, giải mã theo thứ tự dưới lên. REKEY_NODE_ID=0 chỉ gốc của đợt cập
nhật đường khóa; từng node cụ thể nằm trong payload đã xác thực.

Payload multicast dùng khóa gốc AES 256 bit, không dùng CBC hoặc padding.
Nonce GCM 12 byte gồm prefix ngẫu nhiên tám byte riêng mỗi tiến trình và
counter bốn byte không lặp trong tiến trình. Tràn counter bị từ chối; prefix
giữa các tiến trình độc lập có xác suất va chạm rất nhỏ, không phải bảo đảm
duy nhất tuyệt đối trên nhiều máy. Mỗi lần chạy cấp mới toàn bộ khóa. GCM
tag 16 byte nằm trong ciphertext do thư viện trả về. Metadata purpose, epoch
và sequence được xác thực. Khóa mới dùng CSPRNG, không in ra console/trace.

Server khóa tuần tự hóa thay đổi nhóm, chặn multicast trong lúc rekey và
chờ ACK có fingerprint root đúng từ mọi người nhận. Timeout ACK sáu giây.
Nếu một ACK rekey lỗi/timeout sau khi cây đã thay đổi, server đánh dấu trạng
thái khóa chưa chắc chắn và từ chối các thao tác tiếp theo, yêu cầu restart.
Không rollback âm thầm hoặc phát tin khi client chưa đồng bộ. Nếu có thành
viên đang hoạt động offline, Join/Leave bị từ chối trước khi sửa cây.

TCP mất kết nối khi dispatch có thể khiến một số client đã nhận tin và số
khác chưa nhận; server báo thất bại, không tự retry. Không cam kết atomic
multicast hoặc exactly-once. Trạng thái thành viên và khóa chỉ lưu RAM.

## 5. ABAC Policy Engine

Subject phải là thành viên đang hoạt động; Role trong cấu hình server bằng
Publisher; Action đúng MULTICAST. Time theo server thuộc khoảng đóng
08:00:00 đến 18:00:00 Asia/Saigon. Sai hoặc thiếu thuộc tính sẽ DENY trước
khi mã hóa/phát payload. Subscriber vẫn được nhận tin nhóm nhưng không có
quyền yêu cầu server phát tin. Publisher bị thu hồi cũng bị DENY.

Đồng hồ thực lấy UTC+7, không phụ thuộc timezone OS. Demo dùng đồng hồ kiểm
thử server 10:00, ghi rõ ra console. Kiểm tra ngoài giờ sử dụng cụm riêng
hai client với đồng hồ server 19:00; không mở API cho client sửa thời gian.

Tests bao gồm 07:59:59 DENY, 08:00:00 ALLOW, 18:00:00 ALLOW, 18:00:01 DENY;
sai role/action, thiếu thuộc tính và client tự khai role/time trái cấu hình.

## 6. Kịch bản output và chứng minh bảo mật

Demo giữ nguyên bảy dòng mẫu slide 39 theo thứ tự tương đối. Dòng khởi tạo
N=8 được in sau khi tám client nhận khóa ban đầu. Sau đó Client_3 tạm rời,
server rekey và ghi ciphertext khi nó vắng mặt. Client_3 Join lại thực sự,
sinh ba block như yêu cầu. Cách chuẩn bị này giải quyết việc mẫu mở đầu đủ
tám người nhưng vẫn có sự kiện Client_3 Join.

Thử nghiệm Join dùng keyring mới của Client_3 giải mã trực tiếp ciphertext
quá khứ, nhận InvalidTag. Thử nghiệm Leave chụp keyring thực trong tiến trình
Client_7 trước khi rời; cung cấp cả sáu block rekey cho snapshot đó, thử
giải mã rồi thử ciphertext mới. Nó không giải mã được block nào; root cũ
gây InvalidTag với tin mới. Đây là kiểm chứng mật mã, không chỉ kiểm tra
server ngừng gửi tin hoặc so sánh số epoch.

Slide 09/12 gọi điều kiện người mới không đọc quá khứ là Forward Secrecy và
người rời không đọc tương lai là Backward Secrecy. Báo cáo giữ cách gọi của
slide; các log kiểm chứng luôn mô tả chiều thời gian để tránh nhầm thuật ngữ.
Hai tính chất này không phải tuyên bố TLS Perfect Forward Secrecy.

Client_1 xác nhận root mới, sau đó server chỉ báo Multicast Delivered khi đủ
ACK giải mã thành công của bảy thành viên. Server so plaintext từng ACK với
payload đã gửi; demo đối chiếu chính xác cả tập người nhận và toàn bộ
plaintext, không chỉ đếm ACK. Các bước ABAC DENY đối chiếu danh sách tin
nhận trước/sau để chứng minh không có dispatch. Kiểm tra GCM sửa ciphertext
phải bị từ chối. Cuối demo xác
minh worker dừng, exit code bằng 0 và cổng server không còn nhận kết nối.

Console chia ba phần LKH/AES, hai kiểm chứng bảo mật và ABAC, tối đa 24 dòng
chính; các dòng mẫu tiếng Anh giữ nguyên thứ tự tương đối. Phần GIẢI MÃ hiển
thị plaintext từ ACK đã kiểm chứng; ABAC hiển thị Subject, Role, Action và
Time của kết quả server thực sự đánh giá. Phản hồi MULTICAST bổ sung trường
policy cho cả ALLOW/DENY, không đổi các trường cũ. Lần chạy tạo console.txt,
summary.txt dễ đọc và summary.json chi tiết. Console lưu trên đĩa dùng đường
dẫn tương đối để còn đúng khi di chuyển thư mục; console trực tiếp in đường
dẫn tuyệt đối tới summary.txt. Chế độ quiet chỉ xuất JSON trên stdout.

## 7. Kiểm chứng, tái lập và bàn giao

Runtime chỉ cần cryptography; unittest nằm trong Python chuẩn. Ruff phục vụ
lint/format; ReportLab chỉ phục vụ tạo PDF. Bộ tests kiểm tra cây đủ và thưa,
tất cả tám vị trí Leave, nhiều chu kỳ Join/Leave, nhóm rỗng, nonce, GCM,
framing TCP, phát lại kênh, ABAC, xác thực sai và lỗi ACK. Integration chạy
demo thật bằng chín tiến trình và kiểm tra cleanup khi controller bị ngắt.

tools/verify.py chạy tests, lint, format, pip check, demo slide39 và all; lưu
stdout, summary và trace thật vào docs/evidence. Tệp docs/verification.json
ghi thời điểm, phiên bản dependency, số tests, độ phức tạp và hash source.
Phần kết quả thực tế được thêm vào PDF từ chính tệp kiểm chứng này.

Source tách riêng điều phối request, thay đổi thành viên và dispatch multicast
ở server; vòng đọc TCP của client gọi bộ xử lý sự kiện, còn probe kiểm chứng
có hàm riêng. Demo chia theo chuẩn bị, kịch bản slide, bảo mật và ABAC.
Đóng tài nguyên được gom trong finally; close lặp an toàn, worker chỉ xác
nhận hoàn tất sau khi thread dừng. CLI và wire format giữ nguyên.

Công cụ có bộ kiểm thử riêng trong tools/tests, không đưa vào bộ nộp runtime.
Manifest được kiểm tra chính xác tập tệp: từ chối tệp thừa, thiếu, hash sai,
link hoặc đường dẫn vượt thư mục. Kiểm tra lặp sau khi chạy để phát hiện bộ
nộp thay đổi trong lúc nghiệm thu. Bằng chứng mới được tạo trong vùng tạm
rồi thay toàn bộ thư mục docs/evidence, không giữ log cũ khi chạy lại.

Các công cụ phát triển nằm trong workspace. tools/prepare_submission.py xuất
theo allowlist sau khi xác minh hash source, bằng chứng và báo cáo.
tools/verify_submission.py kiểm tra SHA256SUMS, tạo
venv sạch trong thư mục tạm rồi chạy tests và demo từ source đã xuất; không
dùng source hoặc môi trường Lab 9. Bằng chứng độc lập có hash của bộ xuất,
chỉ được kèm lại khi còn khớp. Bộ nộp có README riêng, BaoCao_Lab10.pdf và
HUONG_DAN_TRINH_BAY.md ngay thư mục gốc; evidence/ chứa console, summary,
output tests và kết quả kiểm chứng. Công cụ tạo báo cáo, log phát triển,
dependency phát triển, khóa, venv, cache và PDF giáo trình nằm ngoài bộ nộp.

Các lệnh cài/chạy, khởi động terminal thủ công và vị trí bộ nộp ở README.
Phiên bản được lưu vào nhánh Git riêng; commit và remote được kiểm tra sau
khi hoàn tất để bảo toàn các phiên bản trước.
