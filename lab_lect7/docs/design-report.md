# Báo cáo thiết kế Lab 7

**Client-Centric Consistency Session Proxy Simulator**

Python 3.11+ | 1 proxy + 3 replica | TCP socket | Monotonic Reads và Read-Your-Writes

## 1. Yêu cầu và căn cứ slide

Tài liệu chính là Lect07_consistency_models.pdf của giảng viên. **Slide 37–38**
nằm ở **trang PDF 42–43**, quy định kiến trúc client proxy và ba replica S1/S2/S3,
hai session vector, bảo đảm MR/RYW, mô phỏng trễ mạng và lấy write set khi chuyển
sang replica chưa cập nhật. Slide 31–32, trang PDF 35–36, giải thích cơ chế vector.

| Tiêu chí chấm | Hiện thực và bằng chứng |
|---|---|
| Session vectors và validation: 40% | Vector ba thành phần, so sánh từng thành phần, V_read/V_write theo session; test vector và combined |
| Monotonic Reads và Read-Your-Writes: 30% | Read kiểm tra ngưỡng tại replica; demo MR có đối chứng, RYW theo slide 38 |
| Fetch write set và recovery: 20% | Chặn read, fetch/apply đúng replica đích, chờ replication, peer thay thế, timeout |
| Tài liệu code và báo cáo thiết kế: 10% | Docstring, README, báo cáo Markdown/PDF, trace mẫu, bộ test và kết quả kiểm chứng |

Các mô hình data-centric trong phần lý thuyết và hai bảo đảm Monotonic Writes,
Writes-Follow-Reads được dùng để phân biệt khái niệm, không thuộc bài thực hành
phải triển khai. Kết quả kiểm thử chứng minh hành vi trong mô hình mô phỏng,
không tự quy đổi thành điểm số của giảng viên.

## 2. Kiến trúc và dữ liệu

```text
Client CLI / Demo harness
          |
          | JSON RPC / TCP
          v
        PROXY
   session + V_read/V_write
       /      |      \
      v       v       v
     S1 <--> S2 <--> S3
   store    store    store
   clock    clock    clock
   write log per replica
```

Mỗi node chạy trong một tiến trình riêng với event loop asyncio. Harness là client
điều khiển thử nghiệm: khởi động, chọn cổng, gửi RPC, quan sát trace, kiểm chứng và
dừng tiến trình. Harness không sửa trực tiếp dữ liệu của replica. Proxy cũng không
đọc file của replica; mọi cập nhật đi qua TCP.

Mỗi replica có store key-value, vector ba thành phần theo thứ tự S1/S2/S3, write log
và hàng đợi bản ghi chưa đủ tiền nhiệm. Write lưu origin, sequence, logical version,
session, request ID, key, value. ID write là cặp (origin, sequence). Sequence tăng tại
origin; logical version tăng tại proxy duy nhất để chọn giá trị thống nhất giữa các
write cùng key. Giá trị có version lớn nhất được giữ ở mọi replica.

Logical version không phải physical timestamp và không thay thế vector. Nó giải
quyết trường hợp write cũ đến muộn ghi đè dữ liệu mới. Một read được bảo vệ vẫn
phải đợi đủ lịch sử theo vector, dù replica đã có một giá trị khác mới hơn.

## 3. Vector, write log và bất biến

Vector V = (v1, v2, v3) gồm ba số nguyên không âm. A >= B khi mọi A[i] >= B[i].
Hai vector (2,0,1) và (2,2,0) không so sánh được theo quan hệ này. Hợp nhất vector
lấy maximum từng thành phần, ví dụ merge((2,0,1), (2,2,0)) = (2,2,1).

Thành phần i của clock biểu thị **mọi write từ origin i, sequence 1 đến clock[i],
đã được áp dụng**. Vì vậy nhận W(S1,3) khi thiếu W(S1,2) sẽ giữ W3 trong pending;
clock không tăng và W3 chưa xuất hiện trong store. Khi W2 đến, replica áp dụng
liên tiếp W2/W3 rồi mới tăng clock. Không dùng maximum sequence nhận được để
giả định rằng các write bị thiếu đã có.

Một batch được kiểm tra ID, version và request ID trước khi thay đổi store.
Nhận lại write giống hệt là no-op; tái dùng ID với nội dung mâu thuẫn bị từ chối.
FETCH trả bản ghi sau vector client cung cấp, theo thứ tự origin/sequence và có
phân trang. Proxy lặp fetch đến khi đủ lịch sử hoặc hết deadline.

Khi áp dụng write, clock phản ánh mọi bản ghi đã áp dụng; value của từng key chỉ
đổi nếu logical version lớn hơn bản đang giữ. Do đó thứ tự truyền khác nhau giữa
các origin không làm kết quả cuối khác nhau. Các thao tác thay đổi store không có
await ở giữa, nên CHECK_READ kiểm tra vector và đọc record trên cùng trạng thái.

## 4. Session và thuật toán MR/RYW

Proxy quản lý mỗi session độc lập: chế độ bảo đảm, V_read và V_write. Mỗi session
có khóa asyncio riêng để các RPC đồng thời không làm mất cập nhật lịch sử. Khóa
không ngăn các session khác thực hiện thao tác riêng.

- Ban đầu V_read = V_write = (0,0,0).
- WRITE được gửi đến replica client chọn. Khi nhận ACK, V_write hợp nhất với dot của write vừa được xác nhận; lịch sử write cũ được giữ.
- READ thành công hợp nhất clock của replica vào V_read. Đây là cách theo dõi lịch sử bảo thủ theo toàn bộ trạng thái replica.
- READ thất bại hoặc WRITE chưa được xác nhận không làm tăng session vector.

| Chế độ | Ngưỡng replica phải đạt trước read |
|---|---|
| none | (0,0,0), dùng làm đối chứng |
| mr | V_read |
| ryw | V_write |
| both | merge(V_read, V_write) |

Luồng read: proxy lấy ngưỡng; gửi CHECK_READ tới replica đích. Replica chỉ trả record
khi clock >= ngưỡng. Nếu chưa đủ, proxy ghi sự kiện session_stall. Chế độ fetch
lấy write set từ peer, gửi APPLY tới replica đích và kiểm tra lại. Chế độ wait chỉ
chờ replication. Nếu origin không khả dụng, proxy thử peer khác có cùng write log.

Chỉ sau CHECK_READ thành công mới trả dữ liệu và cập nhật V_read. Không chuyển
read sang replica khác để che việc replica đích còn cũ. Nếu key chưa tồn tại nhưng
vector đủ, kết quả thành công có found=false; đây khác lỗi thiếu lịch sử session.

MR được duy trì vì replica phục vụ lần đọc sau đã áp dụng mọi write quan sát ở
lần đọc trước; quy tắc version ngăn write cũ làm lùi value. RYW được duy trì vì
ngưỡng V_write buộc replica áp dụng mọi write đã được client xác nhận trước read.

## 5. Giao thức, mạng và xử lý lỗi

Mỗi kết nối TCP phục vụ một JSON request/response, UTF-8 kết thúc bằng newline,
tối đa 1 MiB. Reader gom frame khi TCP chia thành nhiều gói; từ chối JSON sai,
frame thiếu newline, dữ liệu quá lớn và vector sai. Response phải khớp request ID.
Value của write tối đa 8 KiB; FETCH giới hạn số bản ghi và số byte của response.

RPC client gồm SESSION, WRITE, READ, STATUS. RPC replica gồm WRITE, CHECK_READ,
FETCH, APPLY, REPLICATE. PING/STOP phục vụ vòng đời demo. Cấu hình mẫu và --help
là giao diện chạy thủ công. Session giữ cố định chế độ bảo đảm; dùng session ID mới
cho chế độ khác. JSON không hợp lệ hoặc tham số sai trả REQUEST_ERROR.

Replication nền pull write log còn thiếu từ peer. Mỗi vòng có sync_interval và
replication_delay trước khi đồng bộ, tạo khoảng thời gian dữ liệu thực sự khác
nhau. Khi không có write mới và các node liên lạc được, các bản ghi cuối cùng lan
truyền đầy đủ và store hội tụ. Có thể tắt nền và chủ động REPLICATE để demo có
thứ tự quan sát xác định.

Mọi chờ mạng có timeout; một read dùng deadline chung cho cả kiểm tra/fetch.
Hết hạn trả SESSION_NOT_READY, không trả stale value như thành công. Replica đích
không hoạt động trả REPLICA_UNAVAILABLE. Peer lỗi được ghi trace và thử lại/đổi
nguồn trong thời hạn cho phép.

WRITE_UNCONFIRMED có nghĩa ACK chưa được nhận, write có thể đã áp dụng. Proxy
giữ attempt để retry đúng request ID, target và payload với logical version cũ.
Replica nhận lại trả bản ghi cũ, không tạo write mới. Tái dùng ID với payload hoặc
target khác bị từ chối. Proxy không tự phát lại write sang replica khác.

## 6. Demo và kiểm chứng

```powershell
python -m session_proxy_lab
python -m session_proxy_lab demo --scenario all
python -m unittest discover -s tests -v
```

Lệnh đầu chạy ba phần: trace RYW slide 38, MR có đối chứng và chờ đồng bộ tại S3.
Output mở đầu bằng kiến trúc CLIENT -> PROXY -> S1/S2/S3 và ý nghĩa hai vector.
Tiêu đề/mục tiêu xuất hiện trước khi mở cụm; chỉ báo sẵn sàng sau khi cả bốn node
phản hồi PING. Bảy bước RYW giữ tiếng Anh để đối chiếu slide, phần giải thích dùng
tiếng Việt không dấu. Mỗi phần có cụm mới và kết luận PASS/FAIL riêng.

MR hiện V_write=(0,0,0) của reader để phân biệt lịch sử đọc với write của chính
client. S3 trì hoãn propagation 500 ms khi read đã bị chặn; kiểm tra read chưa hoàn
tất rồi mới REPLICATE qua TCP. Deadline là 3 giây; thời gian chờ đo bằng đồng hồ
monotonic. Chế độ wait không có proxy fetch.

Vector, value, nguồn fetch và thời gian in ra lấy từ bằng chứng RPC. Trace diễn giải
được in sau khi kiểm chứng, còn JSONL từng node ghi sự kiện trong lúc thực thi.
Cuối demo có bảng ba kết quả, thông báo đóng cụm và một đường dẫn bằng chứng.
all vẫn chạy đủ tám kịch bản; --quiet chỉ trả JSON và mã thoát lỗi được giữ nguyên.

| Kịch bản | Quan sát bắt buộc |
|---|---|
| slide38 | W1 tại S1; V_write=(1,0,0); S2 từ (0,0,0) fetch W1 rồi trả Alice |
| monotonic-reads | S1 có v2, S2 có v1; none đọc v1, MR cập nhật S2 rồi đọc v2 |
| combined | V_read=(1,0,0), V_write=(0,1,0); S3 phải đạt (1,1,0) |
| wait-recovery | S3 giữ (0,0,0) ít nhất 500 ms khi read chờ; chỉ hoàn tất sau REPLICATE |
| timeout | Hết hạn tại S2 chưa đồng bộ; session vector giữ nguyên |
| alternate-source | S1 dừng; S3 cung cấp W1 cho S2 |
| session-isolation | Hai session có lịch sử riêng; write cũ đến muộn không ghi đè write mới |
| background-replication | S2 ban đầu cũ; đồng bộ nền làm S2/S3 hội tụ |

Tests còn kiểm tra vector không so sánh được, write thiếu tiền nhiệm, bản ghi trùng,
xung đột ID, fetch nhiều trang, ghi đồng thời, JSON/TCP lỗi, timeout và mã thoát
CLI. Kết quả thực chạy được ghi trong docs/verification.json, kèm SHA-256 source
và tests để nhận diện phiên bản kiểm chứng. Trace minh họa nằm trong tài liệu
sample-traces.md; log đầy đủ lưu dưới runs/ của từng lần chạy.

Code tách điều phối demo khỏi việc chạy từng kịch bản và in bảng tổng kết. Proxy
và replica dùng chung kiểm tra giới hạn value để giữ cùng quy tắc 8 KiB. Hồ sơ
kiểm chứng lưu kết quả gọn và hash source; log RPC chi tiết được sinh khi chạy.

Kết quả: **56/56 test và 8/8 demo đạt**, gồm kiểm tra output khớp response, header
trước startup, S3 chờ thực tế, JSON và lỗi không báo PASS. Chi tiết, hash source
và kết quả lint/cú pháp lưu trong docs/verification.json.

## 7. Vòng đời, đóng gói và giới hạn

Harness tự chọn cổng localhost, chờ từng node sẵn sàng và đóng node qua STOP.
Nếu không dừng được thì thu hồi đúng tiến trình con đã tạo. Trên Windows dùng
CREATE_NO_WINDOW và chỉ kết thúc cây PID thuộc cụm hiện tại khi cần. Sau demo,
kiểm tra tiến trình đã thoát và các cổng không còn listener. Startup lỗi hoặc lỗi
assertion cũng đi qua cleanup. Ctrl+C khi demo đang chạy thực hiện cleanup.

ZIP nộp dùng danh sách file cho phép: source, tests, config, README, tài liệu,
PDF và công cụ tạo lại. Không chứa cache, log cũ, dependency cục bộ hoặc PDF sách/
slide. SHA256SUMS.json trong ZIP cho phép kiểm tra toàn vẹn. Bản giải nén được
chạy lại demo và test trong một thư mục độc lập trước khi bàn giao.

Giả định: một proxy duy nhất, ba replica cố định, peer tin cậy, dữ liệu trong RAM.
Mạng có thể chậm hoặc node ngừng phục vụ. Restart bắt đầu dữ liệu mới nên phải
tạo lại cả cụm; không có durable recovery hay nhiều proxy. Đây là simulator cho
session consistency trong phạm vi đề thực hành.
