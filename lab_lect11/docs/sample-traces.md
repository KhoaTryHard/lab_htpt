# Lời trình bày Lab 11 trong 3-5 phút

## 1. Giới thiệu và chạy

"Em xây dịch vụ quản lý đơn hàng bằng FastAPI theo slide 38-39. Client và server
gọi HTTP thật. Các phần cần chứng minh là REST/HTTP, HATEOAS, JWT và OpenAPI 3.0."

```powershell
.\.venv\Scripts\python.exe -m order_service_lab
```

## 2. Phần 1: mẫu slide 39 và HATEOAS (khoảng 1 phút)

```text
[HTTP GET /api/v1/orders/102] -> 200 OK | Payload + HATEOAS _links returned.
[HTTP POST /api/v1/orders/102/pay] -> JWT Validated | State Updated to PAID.
[HTTP DELETE /api/v1/orders/102] -> 409 Conflict | Cannot delete paid order.
```

"Đơn 102 ban đầu CREATED. GET trả payload và link pay/cancel. Client chọn link
pay trong response, gửi Bearer token, server xác minh JWT rồi chuyển PAID.
Xóa đơn PAID bị từ chối 409 đúng mẫu. GET kiểm tra cho thấy dữ liệu còn nguyên.
Lúc này link pay/cancel/delete biến mất, chỉ còn chuyển trạng thái ship."

Chỉ vào ba dòng `[HATEOAS]` ngay dưới mẫu:

"Đây là link lấy từ hai response thật. Trước Pay, trạng thái CREATED có
pay/cancel; sau Pay, PAID có ship. Mỗi link hiển thị method và href. Client gọi
theo link server cung cấp. Dòng CHECK xác nhận lần xóa bị từ chối không đổi đơn."

"Ba dòng mẫu giữ nguyên câu chữ slide; response của Pay thực tế là 200."

## 3. Phần 2: CRUD và chuyển trạng thái (khoảng 1 phút)

Chỉ lần lượt vào bốn dòng POST, PUT, DELETE, GET:

"POST tạo đơn mới trả 201 và Location trỏ đến ID vừa tạo. PUT trả 200, thay
customer thành Nguyễn Thị Bình. DELETE trả 200 và deleted=true. Đọc lại đúng
URI đó nhận 404 vì tài nguyên đã xóa. Các giá trị trên màn hình là response thật."

Chỉ vào hai dòng Cancel và Ship:

"Cancel chuyển CREATED sang CANCELLED, còn link delete. Ship chuyển PAID sang
SHIPPED, chỉ còn self/collection để xem. Như vậy có đủ Pay, Cancel, Ship và
_links thay đổi theo trạng thái."

## 4. Phần 3: lỗi, JWT và OpenAPI (khoảng 1 phút)

"Body có items rỗng nhận 400 Bad Request. Token hợp lệ đã được xác minh ở
bước Pay. Ba ca thiếu token, sai chữ ký và hết hạn đều nhận 401; dữ liệu không đổi."

"Dòng OPENAPI chỉ file openapi.yaml của bộ nộp, phiên bản 3.0.3 đã qua validator.
Contract mô tả endpoint, method, request/response và bearerAuth. Cuối demo ĐẠT
nghĩa là các bước kiểm tra thành công, server/cổng đã đóng."

Nếu giảng viên muốn xem contract, mở **`openapi.yaml`**, chỉ `openapi: 3.0.3`,
`paths`, `components.securitySchemes.bearerAuth` và ví dụ `_links`.

Mở báo cáo PDF khi cần đối chiếu rubric **35% / 25% / 25% / 15%**.
`docs/demo-output.txt` là output đã chạy; `docs/demo-evidence.json` chứa đầy đủ
response và trace. `[LOG]` là đường dẫn tương đối từ thư mục chạy; PID/cổng/
request ID/thời điểm nằm trong hồ sơ này, thay đổi mỗi lần chạy.

Khi nộp: chọn nguyên **`output/submission/lab_lect11`**; dùng README trong đó
để cài/chạy. Không cần mở Swagger hoặc chạy công cụ tạo lại hồ sơ trong buổi trình bày.

## 5. Câu hỏi thường gặp

- **Tại sao DELETE lần hai nhận 404 vẫn idempotent?** Tài nguyên vẫn vắng mặt,
  không có tác động bổ sung; tính idempotent nói về trạng thái.
- **Tại sao có /pay dù REST ưu tiên danh từ?** Lab quy định URL này ngay trong
  mẫu; đây là thao tác chuyển trạng thái dưới tài nguyên orders.
- **HATEOAS có bảo vệ nghiệp vụ không?** Link cho biết thao tác hợp lệ; server
  vẫn kiểm tra trạng thái nếu client cố gọi URL không còn được cung cấp.
- **Dữ liệu có mất khi restart không?** Có, store RAM là lựa chọn cho simulator;
  không nhầm dữ liệu tài nguyên với session đăng nhập.
- **Có phải OAuth đầy đủ không?** Không; bài yêu cầu JWT Bearer filter, CLI
  cấp token chỉ phục vụ thực hành cục bộ.
