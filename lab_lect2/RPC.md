# Lab 02 · Từ một tên đến địa chỉ TCP

Chạy `python run.py --rpc-demo` từ thư mục lab. Chương trình tự dựng năm node, kiểm tra vòng, đăng ký node-c và gọi RESOLVE qua một seed khác. Phần minh họa tập trung vào RPC. Dùng `python run.py` khi muốn xem thêm gửi tin, lỗi node, đổi IP và benchmark.

## Giao diện gọi từ xa (40%)

```text
DhtClient → RPC request → seed._dispatch → resolve_name → Chord và registry
          ← RPC reply   ←    seed        ← record, trace, owner và số hop
```

1. Client gọi stub `DhtClient.rpc` với seed, thao tác RESOLVE, tên node-c và mã request_id duy nhất. Hàm lookup cũng dùng stub này qua cơ chế thử lần lượt các seed.
2. `protocol.encode_message` đổi đối tượng thành JSON UTF-8, đặt trước nó độ dài payload 4 byte big-endian. TCP là luồng byte, nên hai phía phải đọc đủ phần đầu rồi đọc đúng số byte đã khai báo. Giới hạn payload là 1 MiB.
3. Seed đọc khung, giải mã và chuyển op tới `Node._dispatch`. RESOLVE định tuyến theo Chord, lấy bản ghi có revision mới nhất trong nhóm replica. Seed trả phản hồi cùng request_id. Client kiểm tra mã tương quan và trạng thái trước khi sử dụng endpoint.

## Cách đọc trace (40%)

Mở [trace thực tế](evidence/rpc-trace.txt). So sánh request_id ở RPC SEND và RPC RECV. Chỉ ra tên, seed tiếp nhận, owner và trường record.host/port so với địa chỉ node-c lúc khởi động. Trong ví dụ, node-a xác định ngay successor node-e là owner nên hops=0. Ba lần đọc record tại node-e, node-c và node-d vẫn phát sinh RPC. Số hop trên vòng khác số RPC vì RPC còn gồm cuộc gọi đến seed và đọc replica từ xa. Thời gian đo bằng perf_counter tại client bao gồm kết nối, gửi, chờ, nhận và đóng kênh. rpc_count là tổng do client tính sau khi nhận.

## Kết luận và cách trình bày (20%)

Tên node-c vẫn là định danh tra cứu khi địa chỉ thay đổi. Đối chiếu bản ghi đăng ký với dữ liệu nhận về qua một node khác để chứng minh phân giải tên, rồi chỉ ra bước cleanup. Bản demo dừng với mã lỗi nếu bản ghi khác, thiếu xác nhận hoặc còn tiến trình do chương trình tạo.

Trên PowerShell, chạy `$env:PYTHONPATH="src"` rồi `python -m unittest discover -s tests -v`. Test kết nối nhàn rỗi cũng kiểm tra server đóng stream trước khi đợi listener kết thúc.
