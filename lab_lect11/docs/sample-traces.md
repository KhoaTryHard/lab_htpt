# Lời trình bày Lab 11 trong 3-5 phút

## 1. Giới thiệu và chạy

"Em xây dịch vụ quản lý đơn hàng bằng FastAPI theo slide 38-39. Client và server
gọi HTTP thật. Các phần cần chứng minh là REST/HTTP, HATEOAS, JWT và OpenAPI 3.0."

```powershell
.\.venv\Scripts\python.exe -m order_service_lab
```

## 2. Ba dòng mẫu slide 39

```text
[HTTP GET /api/v1/orders/102] -> 200 OK | Payload + HATEOAS _links returned.
[HTTP POST /api/v1/orders/102/pay] -> JWT Validated | State Updated to PAID.
[HTTP DELETE /api/v1/orders/102] -> 409 Conflict | Cannot delete paid order.
```

"Đơn 102 ban đầu CREATED. GET trả payload và link pay/cancel. Client chọn link
pay trong response, gửi Bearer token, server xác minh JWT rồi chuyển PAID.
Xóa đơn PAID bị từ chối 409 đúng mẫu. GET kiểm tra cho thấy dữ liệu còn nguyên.
Lúc này link pay/cancel/delete biến mất, chỉ còn chuyển trạng thái ship."

"Mỗi dòng do server ghi sau xử lý; client đã kiểm tra HTTP response và đối chiếu
request ID. Dòng pay giữ nguyên câu chữ slide, response thực tế là 200."

## 3. Bổ sung đủ yêu cầu chấm

"POST tạo mới trả 201 và Location; PUT thay đủ dữ liệu đơn CREATED. Lặp PUT
không tạo thêm đơn. DELETE thành công trả 200, đọc lại nhận 404. Dữ liệu sai
trả 400 thay vì 422 mặc định của FastAPI."

"Cancel chuyển CREATED sang CANCELLED, có thể xóa. Ship chuyển PAID sang
SHIPPED, sau đó chỉ có link xem. Client đi theo href và method server cung cấp."

"Token thiếu, sai chữ ký và hết hạn đều trả 401 trước xử lý body/nghiệp vụ.
Server không giữ phiên đăng nhập. Khóa và JWT không xuất hiện trong trace."

## 4. Contract và kết quả

"File openapi.yaml là OpenAPI 3.0.3 được validator kiểm tra. Swagger và JSON/YAML
dùng cùng contract; tests đối chiếu route và response thực tế. Cuối demo ĐẠT
nghĩa là các bước đã kiểm tra thành công và server/cổng đã được đóng."

Mở báo cáo PDF khi cần đối chiếu rubric **35% / 25% / 25% / 15%**.
`docs/demo-output.txt` là output đã chạy; `docs/demo-evidence.json` chứa đầy đủ
response và trace. PID/cổng/request ID/thời điểm thay đổi mỗi lần chạy.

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
