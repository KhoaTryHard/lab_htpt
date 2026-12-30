# Kiểm toán HTPT ngày 28–30/12/2026

Đối chiếu dòng 5–10 ở cả hai tab của [đề bài](https://docs.google.com/spreadsheets/d/1TpEiiB_auiIDA9i59zaJcloZLdURmpsq/edit?gid=622720401) với mã nguồn, test và bằng chứng. Bản gốc là `9e36bf3`. Xem chi tiết trọng số và tệp minh chứng trong [Group 1](group1/RUBRIC_CHECKLIST.md) và [Group 2](group2/RUBRIC_CHECKLIST.md). Đây là kết quả kiểm tra kỹ thuật. Giảng viên quyết định điểm.

## Kiểm tra mã nguồn

Python 3.12.10 trên Windows, Node.js 24.22.1, uv 0.12.0. Lab 02 chạy thêm trên Python 3.11.15. Lab 01 dùng uv.lock, Lab 09–11 dùng môi trường riêng với dependency của từng bài. Các lab còn lại chạy bằng thư viện chuẩn. Đã kiểm tra 435 test chức năng, 8 test công cụ Lab 10 và 2 test hồi quy đóng gói.

| Lab | Test chức năng | Kết quả quan sát hoặc đối chiếu |
|---|---:|---|
| 01 | 78 | 120 lượt với RTT 0, 200, 500, 1000 ms. 100 request đăng ký, 20 lỗi định dạng chặn ở client. Server kiểm tra lại dữ liệu. |
| 02 | 33 | Cùng bộ test đạt trên hai phiên bản Python. RPC qua TCP trả kết quả phân giải và đóng cụm. |
| 03 | 11 | P2 kết thúc ở Lamport 5, vector [2, 2, 2], một conflict. Test random kiểm tra bất biến theo seed. |
| 04 | 24 | 20/20 lần bầu lại P4. Ring chuyển tiếp ELECTION và COORDINATOR. OK là phản hồi riêng của Bully. Báo cáo hai trang. |
| 05 | 40 | 10/10 kịch bản TCP. Đọc lại 12 WAL của ba ca, xác nhận 10/20/30 khi commit và 0/0/0 khi abort. |
| 06 | 7 | Hai điều kiện Gifford, 12/25 cấu hình hợp lệ ở N=5, kiểm tra lỗi và phục hồi replica. |
| 07 | 60 | Đủ tám kịch bản TCP, kiểm tra MR, RYW, phục hồi replica cũ và giữ vector khi đọc thất bại. |
| 08 | 40 | 12 chính sách và 321 cặp tập đọc/ghi. Tám kịch bản gồm đồng bộ và tombstone. |
| 09 | 45 | Ba tiến trình, bảy kịch bản, kiểm tra toàn vẹn và phát lại. Hai lần từ chối giữ nguyên revision tương ứng. |
| 10 | 26 | Join 3, Leave 6 block, kiểm tra N từ 8 đến 64. Đối chiếu hai trường hợp từ chối giải mã cùng vai trò, hành động và giờ. |
| 11 | 36 | HTTP thực, trạng thái đơn, liên kết, JWT và OpenAPI 3.0.3. Kiểm tra HTML và cấu hình Swagger UI qua HTTP. |
| 12 | 35 | FileHandle, TTL và close-to-open. Demo TCP phục hồi 7 chunk, so khớp nội dung và hai bản sao mỗi chunk. |

## Sửa lỗi và giới hạn

- Sáu tài liệu môn học được bỏ theo dõi từ phiên bản này. Các bản cũ vẫn có trong lịch sử công khai. Giữ nguyên bản xuất Lab 10 trước đây để tham chiếu.
- Chuẩn hóa LF và tạo lại bằng chứng Lab 08 từ bản checkout sạch. Test mới so sánh SHA-256 trong biên bản Lab 08–12 với Git index và nội dung trên đĩa, đồng thời kiểm tra đường dẫn máy và mẫu token trong bằng chứng.
- Lab 10 chỉ ghi trạng thái xác minh dependency sau khi cài và chạy pip check. Log pip thô từng chứa đường dẫn cá nhân đã được bỏ khỏi báo cáo mới.
- Kiểm tra bố cục 32 trang của tám báo cáo PDF. Lab 01, 02, 03 và 06 dùng báo cáo Markdown. Các liên kết của mẫu README Lab 10 được kiểm tra tại thư mục đã xuất.
- Hệ thống mô phỏng chạy trên localhost. Độ trễ, thời gian hội tụ và PID thay đổi theo từng lần chạy. Chi phí rekey tính bằng block logic, số lần gửi TCP còn phụ thuộc số thành viên.

Xem [quy trình dựng và kiểm tra ZIP](README.md#dựng-lại-hai-bộ-nộp-từ-bản-clone-sạch).

## Kiểm tra độc lập sau giải nén

Ngày 30/12, bản sửa cho Windows chuẩn hóa đường dẫn kỳ vọng trong test Lab 05, 07 và 08. Thư mục tạm trên runner có thể dùng tên ngắn 8.3 trong khi ứng dụng trả đường dẫn đầy đủ. Các test vẫn yêu cầu đúng vị trí và số lần hiển thị. Đóng gói lại từ commit đã sửa trước khi ghi biên bản dưới đây.

| Bộ nộp | Commit nguồn | Tệp | Test | Demo | Biên bản và SHA-256 |
|---|---|---:|---:|---:|---|
| Group 1 | 6642cc3 | 177 | 224 | 6 | [verification.json](group1/verification.json) |
| Group 2 | 6642cc3 | 213 | 211 | 6 | [verification.json](group2/verification.json) |

Bản clone sạch từ GitHub đã tạo cả hai ZIP mà không cần bản xuất cũ. Các tệp mã trong hai ZIP khớp nhánh phát hành. Cả 390 tệp gốc vẫn giữ nguyên sau khi chạy. Kiểm tra lại Lab 07 riêng 20 lần cho thấy cả 20 lần đọc hết hạn đều bảo toàn trạng thái phiên. Không cộng các lần chạy lại vào tổng số test.

### Ghi nhận về độ ổn định

Ở lần kiểm tra đầu của ZIP Group 2 ngày 30/12, test ngắt controller Lab 10 báo cleanup không thành công khi hai nhóm chạy đồng thời. Kết quả đó không xác định được thành phần nào chưa đóng. Cùng ca này chạy riêng từ ZIP đạt 10/10 lần. Chạy lại toàn bộ ZIP với cùng SHA-256 đạt 211 test và sáu demo. Không bỏ test hoặc thay đổi điều kiện nghiệm thu. Chưa xác định nguyên nhân của lần lỗi đơn lẻ này.
