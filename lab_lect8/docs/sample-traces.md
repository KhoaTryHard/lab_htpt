# Trình bày Lab 8 và đối chiếu slide 38

## Mở đầu

Chạy `python -m gossip_quorum_lab`. Chương trình mở proxy và năm replica TCP
riêng biệt, tự chọn cổng. Store tại mỗi replica độc lập. Quorum mặc định NR=NW=3:
3+3>5 và 2*3>5, nên tập đọc giao tập ghi và hai tập ghi luôn giao nhau.

## Phần 1: Bob, replica cũ và tombstone

Trace mẫu dưới đây mô tả các giá trị được assert trong kịch bản `slide38`;
thứ tự ACK có thể khác do các socket xử lý đồng thời.

```text
[CLIENT] Write key='user1' val='Bob' (NW=3)
[S1] Write ACK Ver 1 | [S2] Write ACK Ver 1 | [S3] Write ACK Ver 1
[SYSTEM] Write Committed. S4, S5 are stale (Ver 0).
[GOSSIP] S3 initiates Push-Pull with S4; pushed=['user1']
[CLIENT] Delete key='user1' -> Tombstone (Ver 2)
[SYSTEM] Tombstone converged: S1, S2, S3, S4, S5
[PASS] slide38; cleanup=True
```

Ver 0 ở trace nghĩa là key chưa có, không phải một Record được lưu với version 0.
Gossip nền được tắt ở ca này để quan sát chắc chắn S4/S5 còn cũ. Demo chỉ báo
PASS sau khi đọc STATUS thấy cả năm node giữ tombstone version 2.

## Phần 2: Hai chiều trong cùng lượt

S1 ban đầu có bảy key left; S5 có bảy key right. Một lượt S1 -> S5 vừa FETCH các
key right, vừa MERGE các key left. Batch=2 buộc trao đổi nhiều batch. Kết quả
pushed=7, pulled=7 và hai store bằng nhau chứng minh đây là Push-Pull hai chiều.

## Phần 3: Quorum và crash

Dừng S4/S5: ba node còn lại vẫn đủ NR=NW=3. Dừng thêm S3: hai node không đủ
quorum, chương trình phải từ chối đọc và ghi. Việc ghi không được APPLY khi chưa
đủ phiếu PREPARE. Cleanup vẫn phải hoàn tất với node đã crash.

## Các câu hỏi thường gặp

**Gossip có tự chạy không?** Có. Ca `background` bật thread mặc định hai giây,
kiểm tra tick của từng replica và cả ghi/xóa hội tụ mà không gọi GOSSIP thủ công.

**Tại sao không xóa hẳn key?** Peer giữ bản cũ sẽ đưa key trở lại. Tombstone có
version cao hơn giữ thông tin xóa và thắng bản cũ khi hợp nhất.

**Tại sao chỉ dùng một proxy?** Proxy xếp thứ tự thao tác và cấp version cho
simulator. Hỗ trợ nhiều coordinator độc lập cần giao thức khóa/đồng thuận bổ sung.

**Tại sao không đổi NR/NW tùy ý từng request?** Một tập đọc mới có thể không
giao tập ghi của chính sách trước. Bản này cố định chính sách mỗi phiên và yêu
cầu request xác nhận cùng ngưỡng; tạo cụm mới khi đổi chính sách.

**WRITE_UNCERTAIN có nghĩa là chưa ghi?** Không. Ca `uncertain-write` trì hoãn
ACK sau merge; ba replica đã ghi nhưng proxy chỉ nhận hai ACK trước timeout.
Retry cùng ID, payload và targets giữ version, không ghi lần hai.

**Có bảo đảm dữ liệu sau khi tắt máy không?** Store ở RAM theo yêu cầu bài.
Bắt đầu phiên mới bằng toàn bộ cụm; ACK chỉ xác nhận đã cập nhật bộ nhớ.

## Bằng chứng

`summary.json` trong thư mục run lưu phản hồi từng bước và cleanup. Trace từng
node ở `trace/<node>/trace.jsonl`. `docs/verification.json` lưu kiểm chứng source
cuối. Báo cáo PDF trình bày kiến trúc và bảng đối chiếu rubric của giảng viên.
