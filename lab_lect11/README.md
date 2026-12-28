# Lab 11 - RESTful Order Management & OpenAPI

Python **3.12+**, FastAPI và một server HTTP thật. Bài theo **slide 38-39,
trang PDF 43-44** của `Lect11_web_services_soa.pdf`, giảng viên Lê Hà Thanh.

## 1. Cài một lần, chạy một lệnh

Mở PowerShell trong `lab_lect11`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m order_service_lab
```

Những lần sau chỉ chạy lệnh cuối. Demo tự mở server, cấp JWT, gửi HTTP thật và
đóng server/cổng TCP; không cần nhập thêm hoặc mở terminal thứ hai.
Linux/macOS thay `.venv\Scripts\python.exe` bằng `.venv/bin/python`.

## 2. Trình bày ba phần trong 3-5 phút

Output gồm **22 dòng**, chia ba phần. Giữ nguyên ba dòng mẫu slide 39 liên tiếp:

```text
[HTTP GET /api/v1/orders/102] -> 200 OK | Payload + HATEOAS _links returned.
[HTTP POST /api/v1/orders/102/pay] -> JWT Validated | State Updated to PAID.
[HTTP DELETE /api/v1/orders/102] -> 409 Conflict | Cannot delete paid order.
```

| Phần trên màn hình | Điều cần giải thích |
|---|---|
| 1. Mẫu slide và HATEOAS | Đơn 102: GET → Pay → xóa bị 409; vẫn PAID. Ba dòng sau hiện `method/href` của pay, cancel trước Pay và ship sau Pay. |
| 2. CRUD và chuyển trạng thái | POST=201 kèm Location; PUT/DELETE=200; GET sau xóa=404. Cancel → CANCELLED, Ship → SHIPPED, link còn lại đúng trạng thái. |
| 3. Lỗi, JWT và OpenAPI | Body sai=400; JWT thiếu/sai chữ ký/hết hạn=401 và dữ liệu không đổi. Mở `openapi.yaml` khi giảng viên yêu cầu contract. |

Mọi kết quả lấy từ response/trace đã kiểm tra. Dòng Pay giữ nguyên câu chữ slide;
HTTP response thực tế là **200**. Các link có nhãn **Trước Pay/Sau Pay** là
hai response tại hai thời điểm, giúp thấy link chuyển trạng thái thay đổi.
Cuối demo phải có **ĐẠT** và đóng server/cổng TCP **OK**.
Chi tiết lời nói: [kịch bản trình bày](docs/sample-traces.md).

## 3. Nộp nguyên một thư mục

Nộp **`output/submission/lab_lect11`** đã kiểm chứng độc lập. Thư mục có source,
tests, requirements, `openapi.yaml`, README, báo cáo PDF và bằng chứng có hash.
Không cần nộp venv, cache, log runtime hay slide/giáo trình nguồn.

Trong bộ nộp, cài và chạy đúng ba lệnh ở mục 1. File báo cáo nằm tại
`output/pdf/lab11-design-report.pdf`; output tham khảo tại `docs/demo-output.txt`.
Không cần chạy lại các công cụ xuất bài trước khi nộp bộ đã bàn giao.
Nếu đang mở README trong bộ đã xuất, nộp chính thư mục chứa README này.

## Tham khảo: demo riêng và bằng chứng

```powershell
# Chỉ chạy mẫu slide 39
.\.venv\Scripts\python.exe -m order_service_lab demo --scenario slide39
# Toàn bộ demo, stdout chỉ có một JSON
.\.venv\Scripts\python.exe -m order_service_lab demo --scenario all --quiet
```

`--output-dir <dir>` chọn thư mục mới, không ghi đè thư mục đã có.
Lỗi trả exit code 1; Ctrl+C trả 130 và thu hồi tiến trình con.
Mỗi lần demo có `summary.json`, `server/trace.jsonl`, `server/server.log`.
Đường dẫn `[LOG]` tính từ thư mục chạy. PID, cổng, thời điểm và request ID chỉ
nằm trong bằng chứng chi tiết; chúng thay đổi theo lần chạy.
`server/runtime.json` chứa khóa cục bộ, thuộc dữ liệu chạy và không nằm trong bộ nộp.

## Tham khảo: API và quy tắc trạng thái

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

## Tham khảo: chạy thủ công và Swagger UI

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

## Tham khảo: OpenAPI, kiểm thử và tạo lại hồ sơ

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
CI của PR và nhánh main chạy tests, lint/format, contract và demo trên Windows/Python 3.12.

Mã demo chia theo từng phần trình bày; DemoClient trả body/headers/trace của
mỗi HTTP exchange. Bảng TRANSITIONS dùng chung cho nghiệp vụ, link và route.
Hai YAML giữ vai trò contract trong package và file xuất để nộp; tests kiểm tra
chúng đồng nhất. Cache, log, bản xuất cũ và metadata công cụ được bỏ qua bởi Git.

Tạo lại bằng chứng, PDF và bộ nộp:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-report.txt
.\.venv\Scripts\python.exe tools/verify.py
.\.venv\Scripts\python.exe tools/build_report.py
.\.venv\Scripts\python.exe tools/prepare_submission.py --output-dir tmp/submission-check/lab_lect11
.\.venv\Scripts\python.exe tools/verify_submission.py --submission tmp/submission-check/lab_lect11
.\.venv\Scripts\python.exe tools/prepare_submission.py
```

Bản xuất yêu cầu thư mục mới; khi xuất lại hãy dùng `--output-dir` khác hoặc
chuyển bộ xuất cũ sang thư mục tạm trước khi xuất bộ cuối. Source khác hash đã
kiểm chứng sẽ bị từ chối xuất; PDF cũ cũng bị phát hiện.

## Tham khảo: hồ sơ đối chiếu rubric

- [Báo cáo thiết kế](docs/design-report.md) và [PDF](output/pdf/lab11-design-report.pdf).
- [Lời trình bày 3-5 phút](docs/sample-traces.md).
- [Output thực tế](docs/demo-output.txt) và [response/trace đầy đủ](docs/demo-evidence.json).
- [Kết quả kiểm chứng source](docs/verification.json) và [bộ nộp độc lập](docs/submission-verification.json).

Rubric: **REST/HTTP 35% - HATEOAS 25% - JWT/lỗi 25% - OpenAPI/tài liệu 15%**.

## Kiểm tra giữa kỳ qua HTTP

Mở [trace](docs/demo-output.txt) cạnh [response JSON](docs/demo-evidence.json). Tìm đơn 102, so sánh các liên kết trước và sau Pay rồi kiểm tra DELETE trả 409 và đơn vẫn PAID. Theo dõi đơn 103 qua POST, PUT, DELETE và GET trả 404. Đối chiếu Cancel trên đơn 104 và Ship trên đơn 102. Test HTTP kiểm tra trang Swagger tại /docs tải cấu hình /openapi.json và so sánh tài liệu đang phục vụ với [openapi.yaml](openapi.yaml).
