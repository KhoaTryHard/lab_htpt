# Lab 8 - Distributed Gossip & Quorum Simulator

## Mục tiêu và căn cứ

Bài thực hành hiện thực Gifford quorum voting, Push-Pull anti-entropy và Death
Certificates bằng Python. Căn cứ chính là Lecture 08 của giảng viên Lê Hà Thanh,
slide 36-38, trang PDF 41-43. Các bất đẳng thức quorum lấy từ slide 23-24; cơ chế
anti-entropy và tombstone đối chiếu slide 11 và 14.

Source được xây dựng thành package độc lập gossip_quorum_lab. Năm replica và
một proxy chạy thành sáu tiến trình, dùng TCP localhost. Demo và tests chỉ cần
thư viện chuẩn Python 3.11 trở lên. Bản kiểm chứng chính dùng Python 3.12.

## Kiến trúc và dữ liệu

```text
Client CLI -> PROXY -> S1 S2 S3 S4 S5
                       < Push-Pull >
```

Mỗi replica sở hữu một dictionary riêng trong RAM. Không chia sẻ store giữa các
tiến trình. Replica đồng bộ trực tiếp bằng socket, không đi qua proxy. Mỗi node
có TCP server xử lý kết nối đồng thời; replica có thread gossip nền riêng.

| Thành phần | Vai trò |
|---|---|
| Proxy | Kiểm tra quorum, giữ khóa theo key, cấp version và điều phối phiếu/ACK |
| Replica S1-S5 | Store riêng, PREPARE, APPLY, READ và Push-Pull |
| Harness | Chọn cổng, mở sáu tiến trình, chờ ready và xác minh cleanup |
| CLI và demo | Chạy thủ công hoặc kịch bản có điều kiện nghiệm thu |

Cấu trúc theo slide: key -> {value, version_number, is_tombstone}. Value là chuỗi
tối đa 4096 byte UTF-8; key dài 1-256 byte. Version là số nguyên dương; tombstone
có value=null và is_tombstone=true. Key chưa tồn tại khác với tombstone và khác
với giá trị chuỗi rỗng.

Proxy duy nhất cấp version tăng dần trong một phiên. Khóa theo key tuần tự hóa
các thao tác cùng key; các key khác nhau có thể chạy đồng thời. Replica dùng
khóa bảo vệ store, bảo đảm kiểm tra version và cập nhật không bị xen kẽ.

## Gifford quorum voting

Năm replica có trọng số một phiếu mỗi node. Cấu hình mặc định N=5, NR=3, NW=3.
Cần NR+NW>5 để tập đọc giao tập ghi và 2*NW>5 để hai tập ghi giao nhau. Kiểm tra
kiểu số nguyên loại cả boolean. Có 12 cặp hợp lệ: NW=3 với NR=3,4,5; NW=4 với
NR=2,3,4,5; NW=5 với NR=1,2,3,4,5.

NR/NW được chọn khi mở cụm. Client có thể mang ngưỡng để xác nhận chính sách;
ngưỡng khác bị từ chối. Đổi chính sách bằng cụm mới. Đây là lựa chọn giữ giao
nhau giữa các thao tác: cặp NR=1,NW=5 hợp lệ riêng lẻ không cho phép đọc một
replica tùy ý sau lần ghi trước đó chỉ tới ba replica.

### Ghi và xóa

Proxy giữ khóa key, kiểm tra request ID và cấp version cho request mới. Gửi
PREPARE mang key, record và write ID đến các replica ứng viên. PREPARE lưu
phiếu nhưng chưa thay đổi store. Khi đủ NW phiếu riêng biệt, chọn đúng NW node
đã bỏ phiếu làm tập APPLY. Replica chỉ APPLY khi có phiếu trùng khớp, hợp nhất
bản ghi trước rồi trả ACK. Proxy chỉ báo thành công khi đủ NW ACK.

Thiếu phiếu trả QUORUM_UNAVAILABLE và không APPLY. Replica ngoài tập ghi giữ
bản cũ cho đến khi gossip. DELETE dùng cùng đường ghi với tombstone có version
mới; không xóa vật lý mục dữ liệu.

Một coordinator là giả định của simulator. Phiếu PREPARE không phải khóa phân
tán giữa nhiều proxy; thứ tự ghi được bảo đảm bởi khóa của proxy duy nhất.

### Đọc

Thu NR phản hồi từ các node khác nhau và chọn record có version lớn nhất. Bản
tombstone tham gia so sánh như bản thường; nếu thắng, trả found=false và record
xóa để quan sát. Đọc thiếu quorum trả lỗi cùng số phản hồi, không trả dữ liệu cũ
như một kết quả thành công.

### Retry và timeout

Lịch sử request ghi nhớ nội dung, version, tập APPLY và kết quả thành công. Retry
cùng ID/nội dung giữ nguyên version và tập đích; payload khác bị từ chối. Cập nhật
trùng là idempotent, bản cũ đến trễ không ghi đè bản mới. Nếu replica đã giữ bản
mới hơn, APPLY cũ không được xác nhận thành một cập nhật mới thành công.

Thiếu ACK sau APPLY trả WRITE_UNCERTAIN: dữ liệu có thể đã được ghi một phần
hoặc toàn bộ, không rollback. Kết quả thành công được replay là xác nhận thao tác
gốc. Chờ khóa và RPC có deadline; thiếu quorum không dẫn đến vòng chờ vô hạn.
Quorum overlap trong phiên này không được suy rộng thành linearizability cho
mọi lịch ghi lỗi, retry và timeout. ACK xác nhận RAM, không xác nhận lưu đĩa.

## Push-Pull anti-entropy

Sau khi bind socket thành công, mỗi replica mở thread riêng. Mặc định cứ hai
giây thread chọn ngẫu nhiên một peer khác trong membership và khởi tạo một lượt
Push-Pull. Gặp peer chết hoặc phân vùng thì ghi trace lỗi; vòng nền tiếp tục ở
chu kỳ sau. Gossip vẫn hoạt động khi proxy không tham gia đồng bộ.

Một lượt lấy digest key/version phân trang của peer, so sánh với snapshot store
cục bộ, FETCH các bản mới hơn từ peer và MERGE các bản mới hơn sang peer. Cả hai
hướng được thực hiện trong cùng lượt. Batch mặc định 16, tối đa 32, giới hạn
frame 1 MiB. Kịch bản nghiệm thu dùng batch=2 và bảy key mỗi phía để bắt buộc
phân trang và truyền nhiều batch.

```text
incoming.version > local.version: replace
incoming.version < local.version: keep local
incoming.version == local.version: require identical content
```

Store không bị đóng băng suốt một lượt mạng. Nếu ghi xảy ra xen kẽ, các lượt kế
tiếp tiếp tục sửa phần còn lệch. Bảo đảm hội tụ áp dụng khi ghi đã ổn định và mạng
cho phép trao đổi trở lại; kết luận hội tụ dựa trên polling trạng thái có deadline.

## Tombstone và Erasure Paradox

Xóa vật lý làm sự vắng mặt không phân biệt được với một update chưa nhận; peer
giữ bản cũ có thể truyền lại dữ liệu. Tombstone giải quyết bằng một record xóa
có version lớn hơn. Digest, FETCH và MERGE truyền tombstone như record bình
thường. Node giữ bản cũ khi nối lại nhận version xóa cao hơn và không hồi sinh key.

Simulator giữ tombstone suốt phiên vì không có cận chắc chắn cho thời gian node
mất kết nối. Không purge theo đồng hồ tùy ý. PUT chủ động với version cao hơn
được phép tạo lại key, khác với việc dữ liệu cũ tự hồi sinh.

## Giao thức, vòng đời và quan sát

RPC dùng JSON UTF-8 với prefix độ dài 4 byte big-endian; một request/response
trên mỗi kết nối. Parser kiểm tra frame thiếu/quá lớn, JSON lỗi, field trùng và số
không hữu hạn. Response khớp request ID. Giới hạn byte và batch giữ payload có
kích thước hữu hạn. Kết nối được đóng bằng context manager.

Harness chọn sáu cổng localhost, khởi động tiến trình ẩn trên Windows và kiểm tra
PING/ready qua TCP. Mở đủ sáu process trước khi chờ readiness với deadline chung.
Demo mặc định dùng cùng cụm cho ba phần. Khi kết thúc, lỗi hoặc Ctrl+C, yêu cầu STOP, chờ có giới hạn,
kill nếu cần. Chỉ xác nhận cleanup khi mọi tiến trình kết thúc và sáu endpoint
không còn TCP listener.

Fault controls cho phép tắt gossip, chặn liên kết, trì hoãn đọc/ACK và chọn tập
quorum ứng viên. Các điều khiển phục vụ kiểm chứng trong localhost tin cậy.
Trace JSONL từng node ghi ready, vote, vote_quorum, merge, write_ack,
write_result, read_quorum, gossip_tick và gossip_complete.

## Demo và kiểm chứng rubric

| Hạng mục | Trọng số | Minh chứng nghiệm thu |
|---|---|---|
| Gifford quorum | 35% | Hai bất đẳng thức; 12 chính sách, 321 tập đọc/ghi TCP; max version, crash, retry |
| Anti-entropy | 30% | Thread hai giây, peer ngẫu nhiên, Push-Pull hai chiều và nhiều batch |
| Tombstone | 25% | DELETE tăng version, hội tụ cả năm node, bản cũ nối lại không hồi sinh |
| Tài liệu | 10% | README, báo cáo PDF, trace mẫu, lệnh chạy và bằng chứng có hash |

```text
[CLIENT] Write user1=Bob, NW=3
[S1/S2/S3] ACK version 1
[SYSTEM] S4/S5 absent, interpreted as version 0
[READ] NR=3: S1=v1, S4=v0, S5=v0 -> Bob (max version)
[GOSSIP] S3 Push-Pull Anti-Entropy with S4...
[S4] Memory State Updated -> Bob (Ver 1)
[CLIENT] DELETE user1 -> tombstone version 2
[SYSTEM] S1..S5 have tombstone version 2
```

Demo mặc định tự chạy ba phần trên một cụm. Phần 1 đối chiếu trace slide 38,
đồng thời đọc từ S1/S4/S5 để thấy việc chọn version cao nhất. Phần 2 dùng một key
left ở S1 và một key right ở S5, minh họa hai chiều Push-Pull trong cùng lượt.
Phần 3 bật thread nền tại cả năm replica, hiện peer thực tế và thời gian PUT/DELETE
hội tụ 5/5. Không gọi đồng bộ thủ công ở phần 3.

Gossip nền tạm tắt ở phần 1-2 để quan sát trạng thái cũ. Mỗi dòng kết quả chỉ xuất
sau khi bước tương ứng đã được xác minh qua TCP, trong lúc cụm còn chạy. ACK
được sắp theo tên node khi hiển thị; trace giữ thứ tự thực tế. Kết thúc kiểm tra
cleanup một lần. Lỗi dừng demo ngay; output thường khoảng 35 dòng.

Tám kịch bản mở rộng giữ các ca crash, ROWA, timeout, retry và nhiều batch để
kiểm thử. Người trình bày chỉ cần lệnh mặc định; các ca bổ sung dùng khi được hỏi.

```powershell
python -m gossip_quorum_lab
python -m gossip_quorum_lab demo --scenario all
python -m unittest discover -s tests -v
```

## Kết quả kiểm chứng

Ngày 28/12/2026 với Python 3.12.10, 40/40 test đạt sau 105,557 giây. Demo mặc định đạt 3/3 phần trên một cụm và bộ mở rộng đạt 8/8 ca. Chi tiết trong docs/verification.json.


Trong lần chạy ghi ở docs/demo-output.txt, năm replica cùng nhận giá trị phiên bản 5 sau 1,64 giây và bản xóa phiên bản 6 sau 2,02 giây. Chu kỳ 2 giây tính từ lúc bật gossip, không tính riêng từ từng yêu cầu. Thời gian hội tụ thay đổi theo thời điểm ghi và peer được chọn. Một replica giữ phiên bản 5 khi gia nhập lại phải nhận bản xóa 6 vì quy tắc so sánh phiên bản áp dụng cho cả tombstone.

Test TCP duyệt 12 chính sách hợp lệ. Với từng tập ghi, test đọc qua từng tập đọc có kích thước quy định và so sánh bản ghi trả về với bản đã ghi. Cả 321 cặp tập đều trả về đúng bản ghi.

## Giả định và giới hạn

Membership cố định, peer tin cậy, một proxy, dữ liệu/vote/lịch sử request trong
RAM. Dừng toàn bộ cụm trước khi mở phiên mới; không restart riêng proxy để tiếp
tục với replica cũ vì mất bộ đếm version và lịch sử. Không có lưu bền vững, proxy
failover, membership động hoặc consensus. Tombstone, vote, request history và
log chưa có garbage collection cho workload dài hạn. STATUS dành cho store nhỏ
trong lab; digest đồng bộ được phân trang.

Package không import chéo lab. Cách quản lý tiến trình và tạo báo cáo được điều
chỉnh từ Lab 7 của cùng repository; logic quorum/gossip/tombstone thuộc Lab 8.
Dependency ReportLab chỉ cần khi tái tạo PDF, Ruff chỉ cần khi kiểm tra lint.

## Tài liệu tham khảo

- Lê Hà Thanh. Lecture 08: Consistency Protocols, Replica Management, and Quorum Systems. Slide 11, 14, 23-24, 36-38.
- Andrew S. Tanenbaum và Maarten van Steen. Distributed Systems: Principles and Paradigms, ấn bản 2. Nội dung replication, epidemic protocols và quorum voting.
- David K. Gifford. Weighted Voting for Replicated Data. SOSP, 1979.
- Alan Demers và cộng sự. Epidemic Algorithms for Replicated Database Maintenance. PODC, 1987.
