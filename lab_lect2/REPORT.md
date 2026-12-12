# Báo cáo Lab 02 - Mini-DHT Registry và Messaging Client

## 1. Yêu cầu và cách nghiệm thu

Trang 38 của `Lect02_Distributed_Communication_and_Naming.pdf` yêu cầu xây dựng
mini-DHT registry và messaging client, giao tiếp bằng Sockets/MPI, finger table
cho flat name resolution với độ phức tạp kỳ vọng `O(log N)`, và hệ thống chịu
lỗi có thể discover/message một node sau khi IP của node thay đổi. Slide không
yêu cầu giao diện và không ghi trọng số điểm.

Toàn bộ kịch bản thực hành được chạy bằng:

```powershell
python run.py
```

Chỉ cần Python 3.11+. Lệnh tự cấu hình module path, chạy năm tiến trình node,
kiểm tra các tình huống, benchmark và dọn tiến trình. Không cần Docker hoặc
package ngoài. README có các lệnh riêng để giải thích từng thao tác.

| Yêu cầu | Cơ chế | Bằng chứng trong kết quả |
|---|---|---|
| Registry và messaging client | REGISTER, RESOLVE, SEND, DELIVER | Bản ghi trả đúng endpoint; ACK và inbox |
| Giao tiếp node | TCP sockets, JSON framing | Năm PID độc lập; RPC qua TCP |
| Chord finger table | 32 finger entries, successor/predecessor, stabilize | Kiểm tra topology qua hai lượt; benchmark mặc định 4/8/16 node, lệnh đầy đủ có thêm 32 node |
| Chịu lỗi | Successor list, replication, retry/deadline | Dừng owner registry, lookup và gửi thành công qua node còn sống |
| IP thay đổi | Stable ID, revision, đăng ký lại và SQLite | IP loopback đổi thật, ID giữ nguyên, revision tăng, inbox còn tin và nhận thêm tin mới |

## 2. Kiến trúc và giao thức

Mỗi node chạy một TCP server riêng, có SQLite riêng và tham gia vòng Chord:

- `node_id = SHA256("node:" + name) mod 2^32`, không phụ thuộc IP.
- Registry key là `SHA256("service:" + name) mod 2^32`.
- Predecessor, successor, successor list và 32 finger entries được duy trì bằng
  stabilize/notify, kiểm tra peer, sửa finger và đồng bộ replica.
- SQLite lưu identity, endpoint revision, registry và inbox.

Client bên ngoài chỉ giữ seed endpoint, gửi RPC tới node để tra cứu và gửi tin.
Client không mở listener, không có predecessor/successor, không tạo database
và không trở thành thành viên của vòng.

Frame TCP:

```text
4 byte unsigned big-endian length | JSON UTF-8 payload
```

Payload là object có `request_id` và `op`; response phải khớp request ID. Frame
tối đa 1 MiB. Các operation chính:

| Operation | Chức năng |
|---|---|
| PING, STATUS, LIST_MESSAGES | Sẵn sàng, topology/registry và inbox |
| FIND_SUCCESSOR, FIND_SUCCESSOR_LINEAR | Finger routing và baseline đi qua successor |
| NOTIFY, ANNOUNCE | Hội tụ topology, lan truyền endpoint mới |
| STORE_RECORD, GET_RECORD, RESOLVE, REGISTER | Lưu bản sao và phân giải tên |
| SEND, DELIVER | Tra cứu đích và giao tin có ACK |

`NodeRef` và bản ghi registry mang tên, node ID, host, port, revision. Revision
cũ bị bỏ qua; cùng revision nhưng khác nội dung bị từ chối. Các RPC tái sử dụng
TCP; mỗi kênh tuần tự hóa request/response để giữ tương quan chính xác.

## 3. Routing, replication và giao tin

Finger table cho phép bước nhảy theo khoảng lũy thừa hai trên vòng ID. Node
chọn finger gần khóa nhất nhưng vẫn nằm trước khóa theo chiều kim đồng hồ;
lookup có số hop kỳ vọng `O(log N)` trong vòng ổn định. Khi finger/successor lỗi,
node thử ứng viên còn lại và successor list, phát hiện loop và giới hạn 64 hop.

Owner và tối đa hai successor cùng lưu bản ghi. Khi vòng có ít nhất hai node,
REGISTER chỉ thành công khi owner và ít nhất một replica ACK. Lookup đọc nhóm
replica có kích thước cố định và chọn revision mới nhất; không quét toàn bộ
membership. Owner lỗi thì thử định tuyến lại tối đa một lần, có thể dùng tối đa
ba replica hint riêng của tên đó. `NOT_FOUND` được phân biệt với
`LOOKUP_UNAVAILABLE`. Giới hạn ba lần đọc áp dụng cho lookup vòng ổn định; lookup
đang phục hồi có thể có thêm lượt thử.

Luồng gửi:

```text
client -> seed -> Chord owner -> registry endpoint -> DELIVER -> SQLite commit -> ACK
```

`message_id` giữ nguyên trong mọi retry. Node đích kiểm tra tên và node ID người
nhận, ghi SQLite trước khi ACK. Cùng ID/cùng nội dung được trả duplicate và
không thêm tin; cùng ID/khác nội dung trả `MESSAGE_CONFLICT`. RPC thường timeout
mặc định hai giây; gửi có deadline mặc định 30 giây. Hết deadline trả
`DELIVERY_TIMEOUT`, không tuyên bố giao thành công khi chưa có ACK.

Replication là nhất quán cuối cùng, với một chủ thể cập nhật mỗi tên. Hệ thống
không triển khai consensus hoặc quorum đầy đủ.

## 4. Kịch bản CLI tự động

Mỗi lượt ưu tiên cổng 7101-7105 và kiểm tra cả `127.0.0.1`, `127.0.0.2`. Nếu cổng
bận thì chọn dải khác; tùy chọn `--base-port` yêu cầu chính xác một dải và báo
lỗi khi không sử dụng được. Cổng bận không làm chương trình dừng listener khác.

Năm tiến trình node-a đến node-e được khởi động với ID 32-bit. Bộ readiness đọc
STATUS của đủ node dự kiến, xác nhận ID duy nhất, cùng số bit, predecessor,
successor và tất cả finger entries đúng qua hai lượt topology không đổi. Hai
vòng singleton tách rời không được xem là hội tụ. Oracle chỉ kiểm chứng kết
quả, không cung cấp topology cho DHT.

Registry đăng ký lại endpoint hiện tại của node-c và lookup qua peer, in owner,
trace, hop count, RPC count và số lần đọc replica. Sau khi gửi tin đầu tiên,
resend cùng ID phải trả duplicate và inbox vẫn có đúng một tin.

Để kiểm tra chịu lỗi, chương trình xác định owner thực tế của bản ghi node-c
rồi dừng tiến trình đó; node nhận tin vẫn online. Với tập tên và hàm băm hiện
tại, owner là node-e. Các node còn sống hội tụ lại, lookup trả đúng bản ghi,
gửi tin thứ hai thành công; sau đó owner khởi động lại và vòng hội tụ.

Đổi IP dừng node-c rồi khởi động lại trên `127.0.0.2`, giữ tên, node ID, cổng và
thư mục SQLite. Lookup qua một node khác phải trả endpoint mới và revision cao
hơn. Inbox trước khi gửi tiếp phải giống inbox trước khi restart; sau khi gửi
tin thứ ba, phải còn đủ ba message ID.

Sau các tình huống nghiệp vụ, năm tiến trình demo được dừng trước benchmark.
Khối cleanup luôn được thực thi khi thành công, lỗi hoặc Ctrl+C. Chương trình
chỉ dọn các tiến trình do nó tạo và giữ dữ liệu cho việc kiểm tra.

## 5. Benchmark và cách đọc kết quả

Lệnh `python run.py` mặc định chạy demo nhanh, dự kiến khoảng 1-2 phút tùy máy.
Benchmark chạy ba cấu hình: 4/8/16 node, một lượt, 100 truy vấn mỗi nhánh mỗi
cấu hình. Có ba nhánh: finger routing, successor-only và resolve tên qua
`DhtClient.lookup()`. Tổng cộng 900 phép đo khi mọi mẫu thành công. Các kiểm tra
năm tiến trình node, registry, messaging, owner lỗi và đổi IP vẫn được chạy đủ.

Để chạy benchmark đầy đủ cùng các tình huống demo:

```powershell
python run.py --benchmark-nodes 4 8 16 32 --queries 1000 --runs 3
```

Lệnh này chạy 12 cấu hình và 36.000 phép đo. Công cụ benchmark độc lập
`scripts/benchmark.py` giữ mặc định 4/8/16/32 node, 1.000 truy vấn mỗi nhánh,
ba lượt. Các số liệu lịch sử bên dưới thuộc cấu hình đầy đủ tại thời điểm đo.

Benchmark tạo TCP node thật trong cùng một event loop; khác với phần demo dùng
năm tiến trình độc lập. Vòng hội tụ tự nhiên rồi mới tạm dừng maintenance để đo
trạng thái ổn định. Chế độ `snapshot` chỉ có ở lệnh benchmark riêng và ghi rõ
trong JSON; lệnh chạy toàn lab luôn dùng `natural`.

Hai nhánh định tuyến dùng cùng source và key. Owner được kiểm chứng sau khi
ngừng đồng hồ; chỉ tổng hợp cặp thành công. Resolve tên được kiểm chứng owner,
endpoint, revision và giới hạn tối đa ba lần đọc replica. Lỗi hoặc sai kết quả
làm toàn lab thất bại, không bị diễn giải thành kết quả đạt.

JSON ghi số mẫu, latency trung bình/P95 nearest-rank, hop trung bình/tối đa,
RPC TCP thực, số lần đọc registry và lỗi từng nhánh. RPC được đếm theo context
của yêu cầu, loại trừ maintenance. Hop Chord không gồm RPC client gọi seed hoặc
đọc replica; `rpc_count` có tính các RPC đó, nhưng không tính đọc SQLite nội bộ.

Terminal in tiến độ và bảng so sánh sau từng cấu hình. Kết quả được lưu ngay
sau mỗi cấu hình hoàn tất; khi lỗi/ngắt, kết quả các cấu hình đã xong vẫn còn.
Latency loopback không đại diện WAN. Benchmark ổn định không đo thời gian
phục hồi; chịu lỗi và đổi IP được kiểm chứng riêng trong demo/test.

### Số liệu lịch sử, ngày 14/11/2026

Tệp `reports/benchmark.json` là dữ liệu cũ được giữ nguyên, không phải kết quả
của lượt chạy hiện tại. Dữ liệu gồm 12 cấu hình natural, 1.000 truy vấn mỗi nhánh,
ba lượt trên Windows/Python 3.11, tổng 36.000 phép đo và không có lỗi.

| Node | Hop finger TB | Hop successor TB | RPC lookup TB | Lookup TB (ms) | Max đọc registry |
|---:|---:|---:|---:|---:|---:|
| 4 | 0.746 | 1.511 | 4.754 | 2.702 | 3 |
| 8 | 1.321 | 3.579 | 5.678 | 2.872 | 3 |
| 16 | 1.747 | 7.407 | 6.499 | 2.851 | 3 |
| 32 | 2.179 | 15.634 | 7.076 | 4.033 | 3 |

Các giá trị là trung bình của ba lượt cùng số mẫu. Finger routing tăng chậm khi
kích thước vòng tăng, successor-only tăng gần tuyến tính. Kết quả phù hợp với
kỳ vọng `O(log N)`, không phải chứng minh cho mọi phân bố ID/mô hình lỗi.

## 6. Bằng chứng và kiểm thử

Mỗi lượt tạo thư mục mới `reports/runs/<thời-gian>-<mã-lượt>/`, chứa `demo.json`,
`benchmark.json`, `run.log`, manifest endpoint và SQLite/log từng node. Không
xóa hay ghi đè dữ liệu của lượt trước. Timestamp dùng múi giờ UTC+7.

`demo.json` ghi PASS/FAIL từng bước, kết quả RPC, topology, IP/ID/revision,
inbox và PID/exit code của mọi tiến trình đã tạo, kể cả tiến trình đã restart.
Bước chưa chạy ghi SKIPPED. Toàn lab trả 0 khi mọi bước đạt, 1 khi có lỗi và 130
khi Ctrl+C; kết quả bị ngắt mang trạng thái CANCELLED.

Kiểm thử chạy bằng thư viện chuẩn:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

Các nhóm kiểm thử:

- Toán Chord: interval wrap, successor boundary, hash và kích thước finger table.
- Protocol: frame ghép/tách, Unicode, giới hạn 1 MiB và request ID.
- Tích hợp TCP: join/lookup, replica, owner lỗi, revision cũ, thay endpoint giữ ID,
  client không join, chống trùng, conflict, sai người nhận và delivery deadline.
- CLI thật: register, lookup, send, status, inspect và inbox qua subprocess.
- Chạy trọn `run.py` từ thư mục khác, không có PYTHONPATH, với benchmark nhỏ;
  chạy lại giữ nguyên báo cáo trước và tự đổi cổng khi 7101 bận.
- Lifecycle: lỗi khởi động node thứ hai phải dọn node thứ nhất; cổng relocation
  bị chiếm; cổng yêu cầu bị chiếm giữ nguyên listener; SIGINT giữa khởi động
  trả 130 và không còn listener của các node đã tạo.

Cấu hình Docker được kiểm tra bằng `docker compose config`, cả cấu hình thường
và ghi đè IP. Chạy container thực tế cần Linux Engine; demo Python không phụ
thuộc điều kiện này.

## 7. Câu hỏi ôn tập trên slide

**Vì sao RPC client/server stubs cần cùng đặc tả?** Để thống nhất tên thủ tục,
thứ tự/kiểu tham số, kiểu kết quả và wire format. Hai phía có thể truyền được
byte nhưng giải mã sai hoặc gọi sai hàm khi khác đặc tả.

**Khi nào MOM phù hợp hơn RPC?** Khi sender/receiver không cần chạy đồng thời,
receiver tạm offline, kết nối chập chờn hoặc tải đến theo burst. Queue tách thời
điểm gửi khỏi xử lý; đổi lại cần xử lý duplicate, retry, thứ tự và giới hạn chờ.

**Vì sao Chord đạt số hop logarithmic?** Finger table tạo bước nhảy theo lũy
thừa hai, mỗi hop giảm đáng kể khoảng cách tới khóa. Successor chính xác là
điều kiện nền tảng để lookup kết thúc đúng.

## 8. Giới hạn

Mô hình mục tiêu là một node lỗi tại một thời điểm sau khi vòng ổn định, còn
ít nhất một seed và replica truy cập được. Chưa có TLS, peer authentication,
split-brain, network partition, quorum, nhiều node lỗi đồng thời hoặc offline
queue sau khi client thoát. Lab không phụ thuộc source/runtime của lect01.

## 9. Kết quả kiểm chứng CLI ngày 17/11/2026

Chạy đúng `python run.py`, không đặt PYTHONPATH, trên Windows/Python 3.11.15:
**PASS toàn lab**, exit code 0, thời gian 323,738 giây (khoảng 5 phút 24 giây).
Năm node độc lập hội tụ; resend không thêm tin; owner node-e dừng thì vẫn gửi
được; node-c đổi `127.0.0.1 -> 127.0.0.2`, giữ ID `1505220508`, revision tăng
`1 -> 2`, inbox giữ đủ ba tin. Cả bảy tiến trình đã tạo qua các lần restart
đều dừng với exit code 0, không còn listener trên hai IP của dải cổng demo.

Benchmark hoàn thành đủ **12 cấu hình, 36.000 phép đo, 0 lỗi**, mọi lookup đọc
tối đa ba replica. Trung bình ba lượt:

| Node | Hop finger TB | Hop successor TB | Lookup TB (ms) |
|---:|---:|---:|---:|
| 4 | 0.746 | 1.511 | 2.541 |
| 8 | 1.321 | 3.579 | 3.380 |
| 16 | 1.747 | 7.407 | 3.032 |
| 32 | 2.179 | 15.634 | 3.945 |

[Bằng chứng demo](reports/runs/20261117-162451-81eb3f0d/demo.json),
[benchmark mới](reports/runs/20261117-162451-81eb3f0d/benchmark.json) và
[nhật ký](reports/runs/20261117-162451-81eb3f0d/run.log).

Bộ unittest đã chạy đạt; kiểm tra bổ sung lỗi tạo tiến trình, chạy lại, cổng
bận, lỗi khởi động, SIGINT và cleanup đều đạt. Test owner failure chờ topology
thực sự hội tụ trong deadline thay cho giả định phục hồi xong sau một giây.
Lệnh benchmark độc lập cũng đạt smoke test ở chế độ snapshot, không cần đặt
PYTHONPATH. Hai cấu hình Compose được xác thực; chưa chạy container thực tế
vì Docker Desktop Linux Engine chưa hoạt động.
