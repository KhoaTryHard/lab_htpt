# Lab 8: Distributed Gossip & Quorum Simulator

Python **3.11+**, năm replica S1-S5 và một proxy chạy thành **6 tiến trình TCP thật**.
Mỗi replica giữ store riêng; thread nền chọn peer ngẫu nhiên mỗi **2 giây** để
Push-Pull anti-entropy. DELETE tạo tombstone có version.

Bài thực hành theo **Lect08, slide 36-38, trang PDF 41-43**. Runtime và bộ test
chỉ dùng thư viện chuẩn. Python 3.12 là môi trường kiểm chứng chính.

## 1. Chạy trình bày

Mở terminal trong `lab_lect8/`:

```powershell
python -m gossip_quorum_lab
```

## 2. Ba phần cần giải thích

Demo tự chọn cổng, mở **một cụm proxy và năm replica TCP** và chạy ba phần:

| Phần | Điều cần trình bày |
|---|---|
| Quorum và trace slide 38 | NR=NW=3; Bob v1 trên S1-S3; đọc S1/S4/S5 chọn v1; S3 đồng bộ S4; xóa bằng tombstone v2, cả năm hội tụ |
| Push-Pull hai chiều | S1 có left, S5 có right; một lượt vừa đẩy left vừa kéo right; cả hai node có đủ hai key |
| Gossip nền mỗi 2 giây | Bật thread ở S1-S5, hiện peer ngẫu nhiên thực tế; PUT và DELETE tự hội tụ 5/5 |

Output khoảng 35 dòng, in từng kết quả ngay sau khi kiểm tra qua TCP, không cần
nhập thêm. Giải thích dùng tiếng Việt không dấu; nhãn giữ để đối chiếu slide.
Ver 0 = absent nghĩa là key chưa có. Gossip nền tạm tắt ở phần 1-2 để thấy bản cũ,
phần 3 bật chu kỳ hai giây và không gọi đồng bộ thủ công. Thời gian và peer thay
đổi giữa các lần chạy. Version tăng xuyên suốt cụm: v1/v2 cho Bob, v3/v4 cho hai
key phần 2 và v5/v6 cho PUT/DELETE nền.

Cuối demo có DAT/CHUA DAT, xác nhận đóng cụm và đường dẫn summary.json.
[Lời thuyết trình ngắn](docs/sample-traces.md) bám theo đúng ba phần.

## 3. Thư mục nộp bài

```powershell
python tools/prepare_submission.py
```

Công cụ in đường dẫn thư mục **lab_lect8** sẵn sàng để nộp. Mỗi lần xuất tạo
thư mục mới, kèm SHA256SUMS.json; chỉ xuất source khớp bản đã kiểm chứng. Thư mục
gồm source, tests, cấu hình, README và PDF; loại cache, runs, tmp và tài liệu
nguồn dung lượng lớn. Mở terminal trong thư mục đó và chạy lại lệnh ở mục 1.

## Kiểm thử và tài liệu

```powershell
python -m unittest discover -s tests -v
```

Bộ test kiểm tra đủ 12 chính sách quorum hợp lệ, 321 tổ hợp tập ghi/đọc qua TCP,
Push-Pull nhiều batch, gossip nền, tombstone sau phân vùng, retry, đồng thời,
timeout, frame lỗi và cleanup. **Ran 0 tests không được xem là đạt.**

Các ca mở rộng chỉ cần khi giảng viên hỏi thêm:

```powershell
python -m gossip_quorum_lab demo --scenario slide38
python -m gossip_quorum_lab demo --scenario all
python -m gossip_quorum_lab demo --quiet
```

`all` giữ tám ca: slide38, push-pull nhiều batch, tombstone nối lại, availability,
rowa, background, retry-order, uncertain-write. `--quiet` chỉ xuất một JSON.
`--output-dir <dir>` cần thư mục mới/rỗng. Lỗi dừng demo, thu hồi cụm và trả mã
khác 0; Ctrl+C trả 130. Mỗi lần chạy lưu bằng chứng mới trong runs; demo mặc định
dùng cluster/trace/<node>/trace.jsonl. Các stdout.log có thể rỗng khi node hoạt
động bình thường; sự kiện nghiệp vụ được ghi trong trace.jsonl.

- [Báo cáo thiết kế](docs/design-report.md)
- [Báo cáo PDF](output/pdf/lab8-design-report.pdf)
- [Lời trình bày và trace](docs/sample-traces.md)
- [Kết quả kiểm chứng](docs/verification.json)

## Chạy thủ công

Mở sáu terminal tại `lab_lect8/`, mỗi terminal chạy một lệnh:

```powershell
python -m gossip_quorum_lab replica --id S1
python -m gossip_quorum_lab replica --id S2
python -m gossip_quorum_lab replica --id S3
python -m gossip_quorum_lab replica --id S4
python -m gossip_quorum_lab replica --id S5
python -m gossip_quorum_lab proxy
```

Terminal client:

```powershell
python -m gossip_quorum_lab write --key user1 --value Bob --nr 3 --nw 3
python -m gossip_quorum_lab read --key user1 --nr 3 --nw 3
python -m gossip_quorum_lab status --node S4
python -m gossip_quorum_lab delete --key user1
python -m gossip_quorum_lab gossip --node S3 --peer S4
```

`config.json` dùng cổng 58180-58185, bật gossip hai giây, NR=NW=3. Có thể thay
cấu hình và truyền `--config <file>` cho **mọi** tiến trình/client. Đường dẫn log
tương đối được tính từ thư mục chứa config. Mỗi node dừng bằng Ctrl+C hoặc
`python -m gossip_quorum_lab stop --node S1` (tương tự S2-S5 và PROXY).

## Quorum và các lệnh quan sát

Với N=5, cần **NR+NW>5** và **2*NW>5**, ngưỡng nguyên 1-5. Chính sách cố định
suốt phiên; `--nr/--nw` trên request xác nhận chính sách hiện hành. Nếu đổi ngưỡng,
dừng toàn bộ cụm, sửa config rồi mở phiên mới. Tự ý đổi từng request có thể phá
giao nhau với lần ghi trước, dù từng cặp riêng lẻ hợp lệ.

```powershell
python -m gossip_quorum_lab control --node S4 --gossip off
python -m gossip_quorum_lab control --node S5 --blocked S1 S2 S3 S4
python -m gossip_quorum_lab control --node S5 --blocked
python -m gossip_quorum_lab control --node PROXY --blocked S4 S5
python -m gossip_quorum_lab control --node S3 --ack-delay 1
python -m gossip_quorum_lab control --node S3 --ack-delay 0
```

`--blocked` trên proxy loại replica khỏi truy vấn; trên replica chặn gossip cả
chiều đi lẫn đến. `--targets S1 S2 S3` trên read/write/delete chọn tập replica
để thực nghiệm. Control không có xác thực và dành cho lab localhost.

WRITE_UNCERTAIN nghĩa là thiếu ACK sau APPLY, dữ liệu có thể đã ghi. Retry dùng
cùng `--request-id`, thao tác, key, value và danh sách targets như ban đầu. Proxy
giữ version và tập APPLY, không rollback. Nếu request đã thành công thì trả lại
kết quả trước; đó là xác nhận của thao tác gốc. Đọc version cao nhất không suy ra
linearizability cho mọi lịch timeout và retry.

Giá trị là chuỗi tối đa 4096 byte UTF-8, key 1-256 byte; chuỗi rỗng là giá trị
hợp lệ. GET key chưa ghi có `record=null`; GET tombstone có `found=false` và kèm
bản ghi xóa. Tombstone giữ đến cuối phiên, PUT mới với version cao hơn có thể tạo
lại key. Store, version, vote và lịch sử request ở RAM; bắt đầu lại bằng cả cụm
mới. Proxy là coordinator duy nhất, không có failover hay phục hồi đĩa.

## Tạo lại hồ sơ

```powershell
python -m pip install ruff
python -m pip install -r requirements-report.txt
python tools/verify.py
python tools/build_report.py
python tools/prepare_submission.py
```

`verify.py` chạy tests, demo mặc định, đủ 8 demo, Ruff, kiểm tra format/cú pháp;
lưu kết quả mới và hash source. PDF dùng Arial hoặc DejaVu Sans, nhận
`--font-dir` nếu cần. Dependency PDF/lint tách khỏi runtime; chạy demo/tests không cần cài chúng.

Source dùng LF theo .gitattributes để hash giữ nguyên sau khi checkout trên
Windows hoặc Linux. Bản trên main gồm đầy đủ source và PDF; không cần giải nén.

### Bằng chứng giữa kỳ

Mở [demo mặc định](docs/demo-output.txt) để theo dõi phiên bản trước và sau đồng bộ, sau đó xem [tám kịch bản](docs/all-output.txt) và [kết quả test](docs/verification.json). Dòng LOG chỉ đường dẫn tương đối trong lần chạy gốc. Chạy lại demo sẽ sinh thư mục mới trong `runs/`.
