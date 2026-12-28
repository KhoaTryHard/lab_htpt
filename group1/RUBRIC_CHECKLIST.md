# Bảng đối chiếu Group 1

Mỗi lab có tối đa 10 điểm. Tỷ lệ dưới đây là trọng số do giảng viên công bố. Cột kết quả ghi nhận các phép thử đã chạy, không quy đổi thành điểm. Đường dẫn minh chứng tính từ thư mục từng bài.

| Lab • dòng | Tiêu chí và trọng số | Minh chứng | Kết quả kiểm tra |
|---|---|---|---|
| 01 • 5 | Kiến trúc và giảm RTT 40% · phân chia giao diện 35% · kiểm tra lại và an toàn 25% | ARCHITECTURE.md · reports/demo-5/analysis.md · reports/benchmark-trace.txt · test/test_server.py | 78 test. 120 lượt đo, 100 POST đăng ký, 20 lần báo lỗi cục bộ. POST sai xác nhận dù có cờ valid vẫn trả 422. |
| 02 • 6 | Stub và marshaling 40% · trace RPC 40% · giải thích 20% | RPC.md · src/dht_lab/client.py · src/dht_lab/protocol.py · src/dht_lab/node.py · evidence/rpc-trace.txt | 33 test trên mỗi bản Python 3.11 và 3.12. RESOLVE node-c qua node-a trả đúng host và port. |
| 03 • 7 | Lamport 25% · Vector 35% · concurrency 20% · log và chất lượng mã 20% | README.md · logical_clock_simulator/core.py · evidence/events.log · evidence/events.jsonl · evidence/random.json | 11 test, 5 seed. Demo có 6 sự kiện, 1 conflict, P2 kết thúc ở L=5 và V=[2,2,2]. |
| 06 • 8 | Hai điều kiện Gifford 45% · cấu hình và sự cố 35% · tài liệu và trace 20% | README.md · replication_lab/model.py · tests/test_quorum.py · evidence/trace.txt | 7 test, 7 kịch bản. Kiểm tra 25 cặp, 12 cặp hợp lệ và 321 tổ hợp tập phiếu. |
| 07 • 9 | V_read/V_write 40% · MR và RYW 30% · phục hồi write set 20% · tài liệu 10% | docs/design-report.md · docs/demo-output.txt · docs/timeout-check.json · output/pdf/lab7-design-report.pdf | 60 test, 8 kịch bản TCP, 20 lần chờ hết hạn giữ lịch sử phiên. |
| 12 • 10 | FileHandle và VFS 30% · Close-to-Open và TTL 30% · chunk và phục hồi 25% · tài liệu 15% | docs/presentation.md · docs/evidence/demo/console.txt · docs/evidence/demo/cluster · output/pdf/lab12-design-report.pdf | 35 test, một server và ba client. Khôi phục 7/7 chunk, mỗi chunk có hai bản sao. |

## Đọc bằng chứng

- Mỗi lab có README ghi lệnh demo và kiểm thử. File mẫu ghi nhận một lần chạy. PID, cổng, giờ, request ID và độ trễ có thể thay đổi.
- Lab 01 đo vòng đăng ký, không cộng thời gian tải JS lần đầu. Khi xác nhận email trùng vẫn cần server.
- Lab 02 chọn nhánh RPC. Chord hỗ trợ tìm owner. Đọc ba bản sao có thể phát sinh RPC ngay khi số hop trên vòng bằng 0.
- Lab 06 chỉ mô phỏng bộ nhớ trong một tiến trình. Lab 07 và 12 dùng TCP localhost. Cả ba có phạm vi lỗi khác nhau, được mô tả trong từng báo cáo.
