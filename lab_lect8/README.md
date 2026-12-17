# Lab 8: Distributed Gossip & Quorum Simulator

Python **3.11+**, năm replica S1-S5 và một proxy chạy thành **6 tiến trình TCP thật**.
Mỗi replica giữ store riêng; thread nền chọn peer ngẫu nhiên mỗi **2 giây** để
Push-Pull anti-entropy. DELETE tạo tombstone có version.

Bài thực hành theo **Lect08, slide 36-38, trang PDF 41-43**. Runtime và bộ test
chỉ dùng thư viện chuẩn. Python 3.12 là môi trường kiểm chứng chính.

## Demo bằng một lệnh

Mở terminal trong `lab_lect8/`:

```powershell
python -m gossip_quorum_lab
```

Demo tự chọn cổng, mở cụm và trình bày ba phần:

| Phần | Điều được kiểm chứng |
|---|---|
| Trace slide 38 | Ghi Bob version 1 trên S1-S3; S4/S5 còn cũ; S3 đồng bộ S4; xóa bằng tombstone version 2; cả năm hội tụ |
| Push-Pull hai chiều | S1 và S5 mỗi bên thiếu bảy key; một lượt trao đổi cả hai chiều, batch=2 |
| Quorum khi node dừng | NR=NW=3: hai replica crash vẫn đọc/ghi được; ba crash trả QUORUM_UNAVAILABLE |

Mỗi phần có tiêu đề, kết quả thật và PASS/FAIL. Kết thúc tự thu hồi tiến trình,
kiểm tra cổng đã đóng và in đường dẫn log. Trace có nhãn tương ứng slide; phần
giải thích console dùng tiếng Việt không dấu để tương thích terminal Windows.

```powershell
python -m gossip_quorum_lab demo --scenario slide38
python -m gossip_quorum_lab demo --scenario all
python -m gossip_quorum_lab demo --scenario background --quiet
```

`all` chạy 8 ca: slide38, push-pull, tombstone, availability, rowa, background,
retry-order, uncertain-write. `background` kiểm tra gossip ngẫu nhiên hai giây và
tombstone hội tụ tự động. `--quiet` xuất JSON; `--output-dir` phải mới hoặc rỗng.
Các ca chủ động quan sát dữ liệu cũ tắt gossip nền để kiểm soát từng bước.

Mỗi lần chạy tạo thư mục mới trong `runs/`, gồm cấu hình, stdout từng tiến trình,
`trace/<node>/trace.jsonl` và `summary.json`. Chỉ báo PASS sau khi kiểm chứng trạng
thái TCP và cleanup; lỗi trả exit code khác 0. Ctrl+C kết thúc demo với mã 130.

## Kiểm thử và hồ sơ nộp

```powershell
python -m unittest discover -s tests -v
```

Bộ test kiểm tra đủ 12 chính sách quorum hợp lệ, 321 tổ hợp tập ghi/đọc qua TCP,
Push-Pull nhiều batch, gossip nền, tombstone sau phân vùng, retry, đồng thời,
timeout, frame lỗi và cleanup. **Ran 0 tests không được xem là đạt.**

Hồ sơ bàn giao gồm source, tests, cấu hình, README, báo cáo Markdown/PDF,
trace mẫu và bằng chứng kiểm chứng mới. Người nộp tự nén thư mục khi cần.
Giữ `gossip_quorum_lab/`, `tests/`, `tools/`, `docs/`, `output/pdf/`, `config.json`,
`pyproject.toml`, `requirements-report.txt` và README. Loại cache, `runs/`, `tmp/`,
file tạm và PDF sách/slide khỏi bản nộp. Đặt toàn bộ thành phần trong một thư mục
`lab_lect8/`; mở terminal tại đó và chạy lệnh demo ở trên.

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
```

`verify.py` chạy tests, demo mặc định, đủ 8 demo, Ruff, kiểm tra format/cú pháp;
lưu kết quả mới và hash source. PDF dùng Arial hoặc DejaVu Sans, nhận
`--font-dir` nếu cần. Dependency
PDF/lint tách khỏi runtime; chạy demo/tests không cần cài chúng.
