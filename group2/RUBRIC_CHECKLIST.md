# Đối chiếu 24 tiêu chí giữa kỳ

[Sheet giảng viên](https://docs.google.com/spreadsheets/d/1TpEiiB_auiIDA9i59zaJcloZLdURmpsq/edit?gid=622720401#gid=622720401) · Group 2 - Midterm Exam Labs · dòng 5–10. Trọng số tính trong từng bài. Kết quả dưới đây là kiểm chứng kỹ thuật, điểm do giảng viên quyết định. Đường dẫn tính từ thư mục lab.

| Lab | Tiêu chí | Trọng số | Kết quả và bằng chứng |
|---|---|---:|---|
|04|Ring|40%|ELECTION tích lũy ID, COORDINATOR công bố ID lớn nhất trong output/trace.log|
|04|Phát hiện lỗi|30%|P5 dừng, heartbeat quá hạn, P4 ổn định 20/20 lần trong output/stress.json|
|04|Trace|20%|output/trace.log ghi thời điểm, vòng bầu và hướng gửi từng bước|
|04|Thiết kế|10%|output/bao_cao_kien_truc_ring.pdf gồm hai trang, so sánh Ring và OK của Bully|
|05|2PC|40%|evidence/results.json ghi 10/10 ca, commit x lần lượt 10, 20, 30 và vote abort giữ 0|
|05|WAL|30%|tools/check_evidence.py đọc lại 12 WAL trong evidence, kiểm tra quyết định, ACK, END và khóa|
|05|Crash và recovery|20%|evidence/coordinator-wait-crash/trace.txt ghi READY, blocking, phục hồi WAIT rồi abort|
|05|Thiết kế|10%|docs/lab5-design-report.pdf trình bày trạng thái và giới hạn chờ quyết định|
|08|Gifford|35%|docs/verification.json và tests/test_integration.py kiểm tra 12 chính sách, 321 cặp tập, 2 và 3 lỗi|
|08|Anti-entropy|30%|docs/demo-output.txt ghi BEFORE, AFTER và peer ngẫu nhiên mỗi 2 giây|
|08|Tombstone|25%|docs/all-output.txt và test_tombstone_rejoin xác nhận bản cũ không phục hồi giá trị đã xóa|
|08|Tài liệu|10%|output/pdf/lab8-design-report.pdf phân tích thời gian hội tụ, docs/sample-traces.md hướng dẫn demo|
|09|KDC|35%|docs/demo-output.txt ghi ba PID Alice, KDC, Bob và năm bước xác thực|
|09|AES và HMAC|30%|Cùng trace ghi Balance=500, BAD_MAC giữ revision 1|
|09|Nonce|25%|REPLAY bị từ chối, revision vẫn bằng 2 sau lần ghi hợp lệ thứ hai|
|09|Cấu trúc|10%|output/pdf/lab9-design-report.pdf mô tả luồng, docs/verification.json có kết quả quét khóa|
|10|LKH|35%|evidence/verification.json ghi Join 3–6 và Leave 6–12 block khi N tăng từ 8 lên 64|
|10|AES multicast|30%|evidence/console.txt ghi giải mã 8/8 rồi 7/7, kiểm tra hai trường hợp InvalidTag|
|10|ABAC|25%|Cùng trace ghi ALLOW lúc 10 giờ và DENY khi sai vai trò, action hoặc thời gian|
|10|Tài liệu|10%|BaoCao_Lab10.pdf phân biệt block, byte và số lần gửi TCP. Xem HUONG_DAN_TRINH_BAY.md|
|11|REST|35%|docs/demo-output.txt ghi đủ CRUD, 200, 201, 400, 404, 409|
|11|HATEOAS|25%|docs/demo-evidence.json ghi pay/cancel khi CREATED, ship khi PAID, liên kết sau Ship và Cancel|
|11|JWT và lỗi|25%|docs/demo-output.txt ghi ba lỗi 401, xóa đơn đã thanh toán trả 409, dữ liệu giữ nguyên|
|11|OpenAPI|15%|tests/test_http.py đối chiếu response, routes, Swagger UI và openapi.yaml 3.0.3. Xem output/pdf/lab11-design-report.pdf|
