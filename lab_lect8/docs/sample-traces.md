# Trình bày Lab 8 theo slide 36-38

## Mở đầu

Chạy `python -m gossip_quorum_lab`. Nói: "Em xây dựng năm replica S1-S5 và một
proxy, mỗi node chạy một tiến trình TCP riêng. Quorum mặc định NR=NW=3, thỏa
3+3>5 và 2*3>5. Mỗi replica giữ store riêng gồm value, version và cờ tombstone."

## Phần 1: Quorum và trace slide 38

```text
[CLIENT] Write key='user1' val='Bob' (NW=3)
[S1] Write ACK Ver 1 | [S2] Write ACK Ver 1 | [S3] Write ACK Ver 1
[SYSTEM] Write Committed. S4 and S5 are stale (Ver 0 = absent).
[READ] NR=3: S1=v1, S4=v0, S5=v0 -> Bob (Ver 1, max version)
[GOSSIP] S3 Push-Pull Anti-Entropy with S4...
[S4] Memory State Updated -> key='user1' val='Bob' (Ver 1)
[CLIENT] Delete key='user1' -> Written as Tombstone (Ver 2)
[SYSTEM] S1..S5 converged via Tombstone gossip (5/5).
[READ] user1 -> da xoa; is_tombstone=true, Ver 2
```

Nói: "Ghi đủ ba ACK mới thành công. S4 và S5 chưa có dữ liệu. Đọc S1/S4/S5
chọn Bob vì version 1 cao nhất. Sau đồng bộ, S4 nhận Bob. Xóa tạo tombstone
version 2 và lan tới cả năm node; đọc thấy tombstone nên trả đã xóa."

Version 0 là ký hiệu key vắng mặt, không phải Record được lưu. Gossip nền tạm
tắt ở hai phần đầu để thấy rõ trước/sau. ACK được sắp theo tên node khi hiển thị;
trace JSONL giữ thứ tự thực tế.

## Phần 2: Push-Pull hai chiều

```text
[BEFORE] S1: left=L, thieu right | S5: right=R, thieu left
[GOSSIP] S1->S5 push=['left'] | S1<-S5 pull=['right']
[AFTER] S1 va S5 cung co left=L, right=R sau mot luot Push-Pull.
```

Nói: "S1 vừa đẩy key left cho S5 vừa kéo key right về. Hai chiều diễn ra trong
cùng một lượt; kết quả cả hai cùng có hai key."

## Phần 3: Gossip nền

Nói: "Bật thread nền tại cả năm replica. Mỗi hai giây node chọn peer ngẫu nhiên.
Không gọi đồng bộ thủ công ở phần này; chương trình chờ trạng thái thật của cả
năm node. Cả PUT và tombstone DELETE đều tự hội tụ."

Output hiện peer thực tế và thời gian đo được, thay đổi giữa các lần chạy.
Version v5/v6 tiếp nối v1-v4 trong cùng cụm. Chu kỳ chờ hai giây cộng thời gian
giao tiếp không có nghĩa mọi lần hội tụ đều đúng hai giây.

Kết thúc: "Ba phần đã đạt, sáu tiến trình đã đóng và các cổng được giải phóng.
README và PDF đối chiếu rubric: 35% quorum, 30% gossip, 25% tombstone, 10% tài liệu."

## Khi giảng viên hỏi thêm

| Câu hỏi | Trả lời ngắn |
|---|---|
| Vì sao tombstone? | Xóa vật lý dễ bị peer giữ bản cũ đưa dữ liệu trở lại; version xóa cao hơn ngăn việc hồi sinh |
| Vì sao một proxy? | Một coordinator xếp thứ tự và cấp version; simulator chưa có failover |
| Đổi NR/NW thế nào? | Sửa config và mở cụm mới; client xác nhận ngưỡng hiện hành để giữ giao nhau với các lần ghi trước |
| Timeout có nghĩa chưa ghi? | Không; WRITE_UNCERTAIN có thể đã áp dụng, retry cùng request ID và payload |
| Có thử node crash không? | Ca availability: hai crash vẫn đủ quorum 3/3, ba crash thì bị từ chối |
| Có lưu đĩa không? | Store trong RAM theo bài; bắt đầu phiên mới bằng cả cụm |

`demo --scenario all` chạy thêm crash, ROWA, retry, timeout và nhiều batch.
Chỉ mở khi cần minh họa bổ sung. summary.json và cluster/trace/<node>/trace.jsonl
giữ bằng chứng; stdout chẩn đoán có thể rỗng khi hoạt động bình thường.
