# Lab 02 - Mini-DHT Registry và Messaging Client

Bài thực hành Communication and Naming dùng Python 3.11+, TCP sockets, JSON
framing, Chord và SQLite. Mỗi node là một tiến trình độc lập; client đứng ngoài
vòng DHT. Toàn bộ runtime và kiểm thử dùng thư viện chuẩn Python.

## Chạy toàn bộ lab bằng một lệnh

Tại thư mục `lab_lect2`:

```powershell
python run.py
```

Lệnh mặc định chạy demo nhanh, vẫn đủ các tình huống đối chiếu yêu cầu slide:
**4/8/16 node, 100 truy vấn mỗi nhánh, một lượt**, tổng **900 phép đo** benchmark.
Thời gian dự kiến khoảng **1-2 phút tùy máy**.

Không cần cài package, đặt `PYTHONPATH`, mở thêm terminal hoặc chạy Docker.
Lệnh tự chạy tuần tự, không hỏi nhập thêm:

1. Chọn năm cổng trống, ưu tiên **7101-7105**; kiểm tra cả hai IP loopback.
2. Khởi động năm tiến trình **node-a đến node-e**, mỗi node có database riêng.
3. Chờ vòng hội tụ: predecessor, successor và đủ **32 finger entries** đúng qua
   hai lượt kiểm tra topology ổn định.
4. Đăng ký `node-c`, lookup qua seed khác và in endpoint, owner, trace, hop,
   số RPC cùng số lần đọc replica.
5. Gửi tin, kiểm tra ACK/inbox rồi gửi lại cùng ID: inbox chỉ có một tin.
6. Dừng owner registry của `node-c`, lookup và gửi qua node còn sống, sau đó
   khởi động lại owner và chờ hội tụ.
7. Đổi IP thật của `node-c` từ `127.0.0.1` sang `127.0.0.2`, giữ tên, ID, cổng
   và database; kiểm tra revision tăng, inbox còn tin cũ và gửi thêm thành công.
8. Dừng cụm demo; benchmark các vòng **4/8/16 node**, **100 truy vấn mỗi
   nhánh**, **một lượt**. So sánh finger routing, successor-only và lookup tên.
9. In **PASS/FAIL** từng tiêu chí và tổng kết toàn lab; giải phóng tiến trình.

Benchmark dùng TCP thật trong cùng một event loop, chờ hội tụ tự nhiên rồi
ngừng maintenance để đo trạng thái ổn định. Ba nhánh được kiểm chứng kết quả
owner/endpoint; không gán trước topology từ oracle. Hop Chord không bao gồm
RPC từ client đến seed hoặc các lần đọc replica. Bảng terminal hiển thị hop,
latency và lỗi; JSON có thêm P95, số mẫu, RPC và số lần đọc registry. Đây là
bằng chứng thực nghiệm về khả năng mở rộng, không phải bảo đảm điểm số.

Terminal in tiến độ từng cấu hình và kết quả khi đo xong 100 truy vấn mỗi nhánh.
Khi toàn bộ kiểm tra đạt, cuối terminal hiện:

```text
KẾT QUẢ TOÀN LAB: PASS
```

Có thể nhấn **Ctrl+C** để dừng; chương trình vẫn lưu kết quả đã có và dọn tiến
trình do nó tạo.

## Kết quả mỗi lượt

Bản nộp gồm mã nguồn, bộ kiểm thử, tài liệu và cấu hình chạy. Kết quả và dữ liệu
được tạo mới khi chạy; mỗi lượt có thư mục riêng dưới
`reports/runs/<thời-gian>-<mã-lượt>/`:

| Tệp/thư mục | Nội dung |
|---|---|
| `demo.json` | PASS/FAIL, thời gian, topology, kết quả RPC, IP/ID/revision, inbox và trạng thái cleanup |
| `benchmark.json` | Các cấu hình đã đo xong; lưu ngay sau mỗi cấu hình |
| `run.log` | Nhật ký trình bày và lỗi chi tiết |
| `data/endpoints.json` | Endpoint cuối cùng của năm node |
| `data/node-*.log`, `data/node-*/node.sqlite3` | Log và SQLite của từng node |

Đường dẫn thực tế được in khi bắt đầu và kết thúc. Dữ liệu các lượt trước
được giữ nguyên. Exit code: **0** khi mọi bước đạt, **1** khi lỗi, **130** khi
ngắt bằng Ctrl+C. Bước lỗi được ghi rõ; các bước chưa chạy mang trạng thái
`SKIPPED`. Mất ACK không được xem là giao tin thành công.

Chạy ngắn hơn để phát triển, vẫn đủ các tình huống nghiệp vụ nhưng benchmark
chỉ đo một kích thước vòng:

```powershell
python run.py --benchmark-nodes 4 --queries 20 --runs 1
```

Chạy benchmark đầy đủ cùng các tình huống demo, cần vài phút tùy máy:

```powershell
python run.py --benchmark-nodes 4 8 16 32 --queries 1000 --runs 3
```

Lệnh đầy đủ đo 12 cấu hình, tổng 36.000 phép đo. Các tùy chọn
`--benchmark-nodes`, `--queries`, `--runs` ghi đè cấu hình mặc định.

Tham số tùy chọn: `--output-dir <thư-mục-cha>` đổi nơi lưu từng lượt;
`--base-port 7201` yêu cầu dùng dải cổng cụ thể. Khi không đặt `--base-port`,
cổng mặc định bận sẽ tự chuyển sang dải trống khác. Khi yêu cầu cổng cụ thể mà
cổng bận, chương trình báo lỗi và giữ nguyên tiến trình đang dùng cổng.
`run.py` xác định project từ vị trí file nên cũng chạy được bằng đường dẫn
đầy đủ từ thư mục khác.

## Đối chiếu yêu cầu trang 38 của slide

| Yêu cầu | Triển khai | Bằng chứng từ một lệnh chạy |
|---|---|---|
| Mini-DHT registry và messaging client | REGISTER/RESOLVE/SEND/DELIVER; client ngoài vòng | Đăng ký, lookup, ACK và inbox |
| Sockets/MPI cho giao tiếp node | TCP, frame `4 byte big-endian length \| JSON UTF-8` | Năm PID độc lập, RPC thật |
| Finger table cho flat naming `O(log N)` | 32 finger entries, Chord routing | Kiểm tra topology và benchmark 4/8/16 node so với successor-only; lệnh đầy đủ có thêm 32 node |
| Chịu lỗi, discover/message sau đổi IP | Successor list, replica, revision, retry, SQLite | Dừng owner; đổi IP thật giữ ID/inbox; lookup qua peer và gửi thành công |

Yêu cầu được tóm tắt từ trang 38 của bài giảng Communication and Naming.
Giải thích kiến trúc, phép đo và ba câu hỏi ôn tập nằm trong
[REPORT.md](REPORT.md).

## Các lệnh riêng để giải thích khi demo

Lệnh một bước hoàn tất rồi tự dừng cụm. Khi muốn thao tác thủ công, mở các
terminal tại thư mục lab, mỗi node dùng một thư mục dữ liệu riêng.

Terminal thứ nhất:

```powershell
$env:PYTHONPATH = "src"
python -m dht_lab.cli node start --name node-a --host 127.0.0.1 --advertised-host 127.0.0.1 --port 7101 --data-dir data/manual-a
```

Terminal thứ hai:

```powershell
$env:PYTHONPATH = "src"
python -m dht_lab.cli node start --name node-b --host 127.0.0.1 --advertised-host 127.0.0.1 --port 7102 --data-dir data/manual-b --bootstrap 127.0.0.1:7101
```

Terminal client:

```powershell
$env:PYTHONPATH = "src"
python scripts/wait_for_ring.py --seed 127.0.0.1:7101,127.0.0.1:7102
python -m dht_lab.cli client status --seed 127.0.0.1:7101
python -m dht_lab.cli client lookup node-b --seed 127.0.0.1:7101
python -m dht_lab.cli client send node-b --from client-01 --message "Xin chao" --message-id manual-001 --seed 127.0.0.1:7101
python -m dht_lab.cli node inspect --seed 127.0.0.1:7102 --messages
python -m dht_lab.cli node inspect --seed 127.0.0.1:7101
```

`client register <name> --host <host> --port <port> --node-id <id> --revision <rev>
--seed <seed>` đăng ký tên dịch vụ. Alias registry không thay đổi tên nhận mà
node đích chấp nhận. Messaging dùng tên thật của node nhận. Dừng các node thủ
công bằng Ctrl+C.

## Docker là phương án bổ sung

Docker Desktop cần Linux Engine đang chạy. Compose gồm năm node và client:

```powershell
docker compose up -d --build
docker compose exec client python /app/scripts/wait_for_ring.py --seed node-a:7000,node-b:7000,node-c:7000,node-d:7000,node-e:7000
docker compose exec client python -m dht_lab.cli client lookup node-c --seed node-a:7000,node-b:7000
docker compose exec client python -m dht_lab.cli client send node-c --from client-01 --message "Xin chao" --seed node-a:7000,node-b:7000
```

Đổi IP bằng cấu hình ghi đè, giữ volume của node-c:

```powershell
docker compose stop node-c
docker compose -f compose.yaml -f compose.ip-change.yaml up -d --build node-c
docker compose exec client python -m dht_lab.cli client lookup node-c --seed node-a:7000,node-b:7000,node-d:7000
docker compose exec client python -m dht_lab.cli client send node-c --from client-01 --message "IP moi" --seed node-a:7000,node-b:7000,node-d:7000 --timeout 30
docker compose down
```

IP chuyển `172.30.0.13 -> 172.30.0.113`; ID giữ nguyên, revision tăng.

## Kiểm thử và benchmark riêng

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
python scripts/benchmark.py --nodes 4 8 16 32 --queries 1000 --runs 3 --output reports/benchmark-new.json
```

Test kiểm tra Chord, protocol, registry, lỗi node, đổi IP, CLI thật, chạy lại,
cổng bận, lỗi khởi động và SIGINT/cleanup. Công cụ `scripts/benchmark.py` giữ
mặc định 4/8/16/32 node, 1.000 truy vấn mỗi nhánh, ba lượt và chế độ `natural`;
`--mode snapshot` chỉ dành cho thí nghiệm có ghi rõ chế độ.
Lệnh benchmark riêng tạo tệp kết quả tại đường dẫn `--output` đã chọn.

Lab chạy độc lập, không phụ thuộc source, server hoặc database của lect01.
Mô hình lỗi mục tiêu là một node lỗi tại một thời điểm, còn seed/replica truy
cập được. Chưa có TLS, xác thực peer, quorum, split-brain, xử lý network
partition hoặc hàng đợi offline sau khi client thoát.

## Chuyên cần · RPC và phân giải tên

Chạy `python run.py --rpc-demo` để chỉ xem yêu cầu RPC của Group 1. Xem [báo cáo ngắn và hướng dẫn thuyết trình](RPC.md) và [ví dụ từ lần chạy thật](evidence/rpc-trace.txt). Chế độ này chỉ tạo demo.json, run.log và dữ liệu cụm.
