# Lab 11 - RESTful Order Management & OpenAPI

Python **3.12+**, FastAPI và một server HTTP thật. Bài theo **slide 38-39,
trang PDF 43-44** của `Lect11_web_services_soa.pdf`, giảng viên Lê Hà Thanh.

## 1. Cài và chạy trình bày

Mở PowerShell trong `lab_lect11`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m order_service_lab
```

Demo không cần nhập thêm. Chương trình mở server ở cổng localhost còn trống,
tạo dữ liệu mẫu, cấp JWT, gửi HTTP thật rồi tự đóng server/cổng TCP.
Linux/macOS thay `.venv\Scripts\python.exe` bằng `.venv/bin/python`.

Ba dòng đầu tiên của phần nghiệp vụ giữ đúng mẫu giảng viên:

```text
[HTTP GET /api/v1/orders/102] -> 200 OK | Payload + HATEOAS _links returned.
[HTTP POST /api/v1/orders/102/pay] -> JWT Validated | State Updated to PAID.
[HTTP DELETE /api/v1/orders/102] -> 409 Conflict | Cannot delete paid order.
```

Đơn 102 ban đầu `CREATED`; client thanh toán qua link `pay` server trả về.
Sau lỗi xóa, client đọc lại và xác minh đơn còn nguyên ở trạng thái `PAID`.
Dòng thanh toán giữ nguyên định dạng slide; HTTP response thực tế là **200**.
Trace do server tạo sau xử lý, demo chuyển tiếp trace đã đối chiếu response.

Phần tiếp theo kiểm chứng POST=201 kèm Location; PUT/DELETE=200;
400/404/409; Cancel, Ship; JWT thiếu/sai/hết hạn=401 và contract OpenAPI 3.0.3.
Cuối output có **ĐẠT**, xác nhận đóng server và đường dẫn `summary.json`.
PID, cổng, thời điểm và request ID thay đổi theo lần chạy.

```powershell
# Chỉ chạy mẫu slide 39
.\.venv\Scripts\python.exe -m order_service_lab demo --scenario slide39
# Toàn bộ demo, stdout chỉ có một JSON
.\.venv\Scripts\python.exe -m order_service_lab demo --scenario all --quiet
```

`--output-dir <dir>` chọn thư mục mới, không ghi đè thư mục đã có.
Lỗi trả exit code 1; Ctrl+C trả 130 và thu hồi tiến trình con.
Mỗi lần demo có `summary.json`, `server/trace.jsonl`, `server/server.log`.
`server/runtime.json` chứa khóa cục bộ, thuộc dữ liệu chạy và không nằm trong bộ nộp.

## 2. API và quy tắc trạng thái

Mọi `/api/v1/orders...` cần `Authorization: Bearer <JWT>`.

| Endpoint | Kết quả thành công |
|---|---|
| GET `/api/v1/orders` | 200, danh sách và link tạo đơn |
| POST `/api/v1/orders` | 201, đơn CREATED và Location |
| GET `/api/v1/orders/{id}` | 200, đơn và `_links` |
| PUT `/api/v1/orders/{id}` | 200, thay thế toàn bộ customer/items của đơn CREATED |
| DELETE `/api/v1/orders/{id}` | 200, `{id, deleted: true}` |
| POST `/api/v1/orders/{id}/pay` | 200, CREATED -> PAID |
| POST `/api/v1/orders/{id}/cancel` | 200, CREATED -> CANCELLED |
| POST `/api/v1/orders/{id}/ship` | 200, PAID -> SHIPPED |

Body POST/PUT gồm `customer` và `items`; mỗi item có `name`, `quantity`,
`unit_price`. Giá và tổng là số nguyên VND. Server cấp `id`, tính `total` và
quản lý `status`; gửi các field này trong body sẽ nhận 400. PUT cần đủ hai
trường đầu vào và trả 404 nếu tài nguyên chưa tồn tại.

| Trạng thái | Link ngoài self/collection |
|---|---|
| CREATED | update, delete, pay, cancel |
| PAID | ship |
| CANCELLED | delete |
| SHIPPED | Không có thao tác thay đổi |

Mỗi link có `href` tương đối với origin server và `method`.
Thao tác không hợp lệ trả **409**; tài nguyên không có trả **404**;
dữ liệu hoặc JSON lỗi trả **400**, bao gồm validation thường là 422 của FastAPI.
JWT không hợp lệ trả **401** kèm `WWW-Authenticate: Bearer` trước khi đọc body.
Lỗi có dạng `{"error": {"code": "...", "message": "..."}}`.

GET không đổi tài nguyên; PUT lặp lại giữ cùng trạng thái; DELETE lần hai trả
404 và tài nguyên vẫn vắng mặt. POST tạo đơn lặp lại sinh ID khác nhau.
Trạng thái nằm trong RAM, reset khi mở server mới. Một khóa bảo vệ thao tác
kiểm tra/cập nhật; lab chạy **một worker**, không cấu hình nhiều worker chia RAM riêng.

## 3. Chạy thủ công và Swagger UI

Terminal 1:

```powershell
.\.venv\Scripts\python.exe -m order_service_lab init
.\.venv\Scripts\python.exe -m order_service_lab serve --seed-demo
```

Mở <http://127.0.0.1:8000/docs>. Terminal 2, cùng thư mục lab:

```powershell
$token = .\.venv\Scripts\python.exe -m order_service_lab token
$headers = @{Authorization = "Bearer $token"}
Invoke-RestMethod http://127.0.0.1:8000/api/v1/orders/102 -Headers $headers | ConvertTo-Json -Depth 10
Invoke-RestMethod http://127.0.0.1:8000/api/v1/orders/102/pay -Method Post -Headers $headers | ConvertTo-Json -Depth 10
# Lệnh dưới cố ý nhận 409 Conflict theo mẫu slide
Invoke-RestMethod http://127.0.0.1:8000/api/v1/orders/102 -Method Delete -Headers $headers
```

Trong Swagger, bấm **Authorize**, dán riêng giá trị token rồi thử API.
Swagger UI tải JavaScript từ CDN nên cần mạng; demo terminal và API không cần CDN.
Dừng server bằng Ctrl+C. `init` chỉ chạy một lần cho mỗi đường dẫn cấu hình;
muốn phiên khác dùng `--config runs/another/runtime.json` cho cả init/token/serve.
`serve --port 8001` đổi cổng. Không có `--seed-demo` thì store bắt đầu rỗng.

Token HS256 có `sub/iat/exp/iss/aud`, hạn 15 phút; khóa ngẫu nhiên 256 bit.
CLI cấp token là tiện ích lab có quyền đọc cấu hình, không phải dịch vụ đăng nhập.
Không có phân quyền theo người dùng hoặc tích hợp thanh toán/vận chuyển thật.

## 4. OpenAPI 3.0 và kiểm thử

[`openapi.yaml`](openapi.yaml) là file xuất để nộp. Nguồn contract nằm trong
package; `/openapi.json`, `/openapi.yaml` và Swagger dùng cùng nội dung.
Contract được viết riêng theo **3.0.3**, không dùng mặc định 3.1 của FastAPI.

```powershell
.\.venv\Scripts\python.exe -m order_service_lab export-openapi
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests gồm nghiệp vụ, mọi chuyển trạng thái, HATEOAS, HTTP thật, JWT,
400 thay 422, idempotency, Pay/Delete đồng thời, contract, output và cleanup.
`Ran 0 tests` không được tính là đạt. Tests chỉ cần `requirements.txt`.

Tạo lại bằng chứng, PDF và bộ nộp:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-report.txt
.\.venv\Scripts\python.exe tools/verify.py
.\.venv\Scripts\python.exe tools/build_report.py
.\.venv\Scripts\python.exe tools/prepare_submission.py --output-dir tmp/submission-check/lab_lect11
.\.venv\Scripts\python.exe tools/verify_submission.py --submission tmp/submission-check/lab_lect11
.\.venv\Scripts\python.exe tools/prepare_submission.py
```

Nộp nguyên thư mục **`output/submission/lab_lect11`**. Có source, tests,
dependency đã khóa phiên bản, YAML, README, báo cáo PDF, bằng chứng và SHA256SUMS.json.
Tạo venv/cài requirements bên trong bộ nộp rồi chạy lệnh ở mục 1.
Bản xuất yêu cầu thư mục mới; khi xuất lại hãy dùng `--output-dir` khác.
Source khác hash đã kiểm chứng sẽ bị từ chối xuất; PDF cũ cũng bị phát hiện.

## 5. Hồ sơ đối chiếu rubric

- [Báo cáo thiết kế](docs/design-report.md) và [PDF](output/pdf/lab11-design-report.pdf).
- [Lời trình bày 3-5 phút](docs/sample-traces.md).
- [Output thực tế](docs/demo-output.txt) và [response/trace đầy đủ](docs/demo-evidence.json).
- [Kết quả kiểm chứng source](docs/verification.json) và [bộ nộp độc lập](docs/submission-verification.json).

Rubric: **REST/HTTP 35% - HATEOAS 25% - JWT/lỗi 25% - OpenAPI/tài liệu 15%**.
