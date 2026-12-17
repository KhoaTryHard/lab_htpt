# Lab 11: RESTful Order Management Service & OpenAPI Contract Simulator

## 1. Mục tiêu và căn cứ

Bài thực hành Hệ thống phân tán, giảng viên Lê Hà Thanh, PTIT, học kỳ 1 năm học 2026-2027. Căn cứ chính là Lecture 11, slide 38-39, trang PDF 43-44. Phần REST/HATEOAS tham chiếu slide 15-20; contract tham chiếu slide 22. Chương trình dùng Python 3.12 và FastAPI, gồm một server HTTP và client demo chạy ở hai tiến trình khác nhau.

| Tiêu chí giảng viên | Tỷ trọng | Hiện thực và bằng chứng |
|---|---|---|
| Resource design và HTTP verbs | 35% | URI orders; GET/POST/PUT/DELETE; 200/201/400/404/409; Location; kiểm thử HTTP thật |
| HATEOAS và state transitions | 25% | _links theo trạng thái; Pay/Cancel/Ship; client gọi link trả về; kiểm tra link biến mất |
| JWT filter và error handling | 25% | HS256; kiểm tra chữ ký/claims trên từng request; 401 trước xử lý; lỗi JSON nhất quán |
| OpenAPI 3.0 và tài liệu | 15% | YAML 3.0.3 được validator kiểm tra; JSON/YAML/Swagger cùng contract; README và PDF |

## 2. Kiến trúc và dữ liệu

Client demo gửi HTTP qua loopback tới Uvicorn/FastAPI. Bộ lọc JWT kiểm tra request trước khi parser body và router xử lý. Router chuyển đầu vào đã kiểm tra sang OrderStore. Store kiểm tra quy tắc nghiệp vụ và tạo biểu diễn có HATEOAS. Middleware ghi trace sau xử lý; client đối chiếu status, response schema và trace bằng X-Request-ID.

Các thành phần tách theo trách nhiệm: API/validation, domain/store, auth/config, contract, server/harness và demo/trace. Bảng TRANSITIONS dùng chung cho nghiệp vụ, HATEOAS và route chuyển trạng thái. DemoClient trả Exchange chứa body, headers và trace sau kiểm chứng; các hàm slide39, crud_and_transitions, errors_and_jwt và openapi_contract xử lý từng phần. Hàm run_demo chỉ điều phối, ghi bằng chứng và thu hồi tiến trình. Contract nhận diện operation từ URI để demo và kiểm thử dùng cùng quy tắc. Không chia sẻ bộ nhớ nghiệp vụ giữa client và server; harness dùng pipe riêng để điều phối vòng đời.

Đơn hàng có id, customer, items, total, status, _links. Item có name, quantity và unit_price. Chuỗi được bỏ khoảng trắng hai đầu và giới hạn 120 ký tự; items có 1-100 phần tử; quantity nguyên từ 1 đến 1000; unit_price nguyên dương tối đa 10^12 VND. Total là tổng quantity nhân unit_price do server tính. Client không được gửi id, total hoặc status trong POST/PUT.

Một RLock bảo vệ đồng thời thao tác kiểm tra và cập nhật. Vì vậy Pay và Delete cạnh tranh trên cùng đơn không thể cùng thành công. Store và ID ở RAM; mở server mới sẽ reset. Không dùng nhiều worker vì mỗi worker có RAM riêng. Stateless ở đây nghĩa là không giữ session đăng nhập, không có nghĩa là không lưu dữ liệu tài nguyên.

## 3. Giao diện REST và mã trạng thái

| Giao diện | Thành công | Ý nghĩa |
|---|---|---|
| GET /api/v1/orders | 200 | Danh sách, mỗi đơn có _links; collection có link create |
| POST /api/v1/orders | 201 | Tạo CREATED; Location trỏ tài nguyên mới |
| GET /api/v1/orders/{id} | 200 | Đọc biểu diễn; không đổi trạng thái |
| PUT /api/v1/orders/{id} | 200 | Thay đầy đủ customer/items của đơn CREATED hiện có |
| DELETE /api/v1/orders/{id} | 200 | Xóa CREATED/CANCELLED; trả id và deleted=true |
| POST .../{id}/pay | 200 | CREATED sang PAID |
| POST .../{id}/cancel | 200 | CREATED sang CANCELLED |
| POST .../{id}/ship | 200 | PAID sang SHIPPED |

400 dành cho JSON/path/body không hợp lệ. Handler validation chuyển 422 mặc định của FastAPI thành 400 theo slide. 404 nghĩa là tài nguyên chưa có hoặc đã bị xóa. PUT không tự tạo tài nguyên tại ID chưa có; slide cho phép PUT thay thế tài nguyên. 409 nghĩa là thao tác xung đột trạng thái hiện tại. 401 dành cho lỗi xác thực, kèm WWW-Authenticate: Bearer. Mọi lỗi có error.code và error.message.

GET an toàn đối với trạng thái đơn hàng. PUT lặp cùng body cho cùng kết quả tài nguyên. DELETE lặp trả 404 từ lần thứ hai nhưng tài nguyên vẫn vắng mặt; idempotency nói về tác động lên trạng thái, không yêu cầu cùng status code. POST tạo đơn lặp sinh các ID khác nhau. Response khai báo Cache-Control: no-store cho biểu diễn có xác thực trong lab.

## 4. Sơ đồ trạng thái và HATEOAS

CREATED -> PAID -> SHIPPED; CREATED -> CANCELLED.

| Trạng thái | Link được cung cấp | Quy tắc |
|---|---|---|
| CREATED | self, collection, update, delete, pay, cancel | Sửa/xóa được; trả link pay và cancel |
| PAID | self, collection, ship | Xóa nhận 409; chỉ còn chuyển sang ship |
| CANCELLED | self, collection, delete | Có thể xóa; không thể thanh toán/giao vận |
| SHIPPED | self, collection | Chỉ xem; không sửa/xóa/chuyển tiếp |

Mỗi link chứa href tương đối theo origin server và method. Client demo dùng collection.create, order.pay/cancel/ship/update/delete để thao tác. Link không hợp lệ không được quảng bá, nhưng server vẫn kiểm tra nghiệp vụ khi client cố gọi URL cũ. Ca DELETE đơn PAID cố ý dùng URL để chứng minh server từ chối đúng ví dụ giảng viên.

Quy tắc đầy đủ không được slide xác định; bảng trên là chính sách tối thiểu của bài. Thanh toán và giao vận là chuyển trạng thái mô phỏng, không tích hợp nhà cung cấp ngoài. Dịch vụ đáp ứng Richardson Level 2 bằng resource, verbs, status codes; đồng thời có hypermedia để client khám phá các chuyển trạng thái theo yêu cầu Level 2+.

## 5. JWT Bearer filter

CLI init sinh khóa ngẫu nhiên 256 bit trong file runtime ngoài Git. CLI token dùng file đó để ký HS256; các claim bắt buộc gồm sub, iat, exp, iss, aud. Token mặc định sống 15 phút. Server cố định thuật toán HS256, xác minh chữ ký, hạn, thời điểm phát hành, issuer, audience và subject không rỗng trên mọi request orders.

Filter chạy trước đọc body. Token thiếu, bị sửa, sai issuer/audience, hết hạn hoặc dùng thuật toán khác trả 401 và không tới nghiệp vụ. Không tạo cookie/session server; client gửi lại Bearer token mỗi request. Trace chỉ ghi jwt_validated và không ghi Authorization, JWT hoặc khóa ký.

CLI cấp token là tiện ích thực hành có quyền đọc cấu hình. Lab không có dịch vụ đăng nhập, phân quyền theo chủ đơn hoặc OAuth authorization server. Môi trường giả định localhost và người vận hành máy đáng tin cậy. Các giới hạn này được ghi rõ để không suy diễn thành tính năng triển khai production.

## 6. OpenAPI 3.0.3 theo contract

Contract YAML là nguồn dùng chung cho tài liệu JSON/YAML và Swagger. Nội dung khai báo paths, verbs, operationId, path parameter, request body, response schema, status codes, Location, WWW-Authenticate và bearerAuth toàn cục. Có ví dụ OrderWrite, đơn 102 PAID kèm link ship và lỗi Cannot delete paid order.

File xuất openapi.yaml phải giống contract trong package. Validator kiểm tra tài liệu theo OpenAPI 3.0.3 thực sự, không dùng schema 3.1 rồi đổi nhãn phiên bản. Tests so sánh path/method với route thật, so sánh tài liệu server với YAML và xác minh response JSON thực tế theo schema. Contract không khai báo endpoint init/token vì hai thao tác đó chỉ là CLI cục bộ.

## 7. Đối chiếu output mẫu giảng viên

Demo chuẩn bị đơn 102 CREATED, cấp token hợp lệ rồi gửi GET, POST pay và DELETE theo thứ tự. Ba dòng dưới đây do server sinh sau xử lý và được client kiểm tra trước khi trình bày.

```text
[HTTP GET /api/v1/orders/102] -> 200 OK | Payload + HATEOAS _links returned.
[HTTP POST /api/v1/orders/102/pay] -> JWT Validated | State Updated to PAID.
[HTTP DELETE /api/v1/orders/102] -> 409 Conflict | Cannot delete paid order.
```

Dòng POST giữ nguyên mẫu slide; response HTTP thực tế vẫn là 200 OK. GET đầu có link pay/cancel; sau Pay, payload PAID chỉ còn link chuyển trạng thái ship. GET kiểm chứng sau DELETE xác nhận đơn 102 vẫn PAID và toàn bộ biểu diễn không đổi. Bằng chứng JSON có event server, status thực, jwt_validated, request ID và response từng bước.

Demo mặc định gồm 22 dòng, chia ba phần để trình bày trong 3-5 phút. Phần 1 giữ ba dòng mẫu liên tiếp, sau đó hiện method/href của pay và cancel ở response CREATED trước Pay, cùng ship ở response PAID sau Pay. Nhãn Trước Pay/Sau Pay chỉ hai response tại hai thời điểm; CHECK xác nhận xóa bị từ chối không làm mất đơn. Phần 2 hiện từng request POST/PUT/DELETE/GET với status, ID, Location hoặc trường được thay đổi; Cancel và Ship hiển thị trạng thái cùng các link còn lại. Phần 3 hiện body sai nhận 400, ba lỗi JWT nhận 401 và vị trí file openapi.yaml đã được kiểm định.

Định dạng trình bày tách khỏi điều phối kịch bản. Dữ liệu hiển thị được đọc từ response/trace đã kiểm tra; mọi dòng thành công chỉ xuất sau kiểm tra tương ứng. Kiểm tra lặp PUT tiếp tục thực hiện nội bộ. PID và cổng nằm trong summary, đường dẫn LOG mặc định tương đối theo thư mục chạy. Server log và response đầy đủ vẫn được lưu riêng để giải thích khi cần, không xen vào màn hình trình bày.

## 8. Kiểm thử và bàn giao

Tests kiểm tra biên dữ liệu, tính tổng, snapshot độc lập, mọi chuyển trạng thái cấm, HATEOAS, idempotency và tranh chấp Pay/Delete. HTTP tests dùng tiến trình server thật, kiểm tra CRUD/status, JWT bảo vệ đủ endpoint, malformed JSON trả 400, response khớp schema và không lộ token trong trace. Demo tests đối chiếu link, customer và Location được trình bày với response thật, kiểm tra ba dòng mẫu liên tiếp, giới hạn 25 dòng, đường dẫn LOG tương đối, UTF-8 và cleanup khi lỗi/Ctrl+C. Một ca lỗi kiểm tra response xác nhận chương trình không in thành công trước khi kiểm chứng xong.

Quy trình verify chạy tests có số lượng lớn hơn 0, demo mặc định, demo riêng slide39, contract validator, Ruff, cú pháp và pip check. Kiểm thử contract độc lập bảo vệ việc nhận diện URI/method và từ chối response sai schema/header. CI cho PR Lab 11 chạy trên Windows/Python 3.12. Kết quả kiểm chứng có hash source để phát hiện bằng chứng cũ. Bộ nộp xuất theo danh sách cho phép và SHA256SUMS.json, là thư mục trực tiếp chứa source và PDF; venv, cache, khóa runtime và giáo trình nguồn được loại khỏi bộ nộp.

Kiểm chứng standalone tạo venv mới, chỉ cài requirements runtime, chạy tests/demo và cài package để kiểm tra YAML được đóng gói. PDF nhúng font tiếng Việt và được kiểm tra hình ảnh. Bằng chứng chi tiết nằm ở docs/verification.json, docs/demo-evidence.json và docs/submission-verification.json. Các kết quả số lượng và thời điểm thực tế được chèn ở phần cuối PDF khi tạo báo cáo.
