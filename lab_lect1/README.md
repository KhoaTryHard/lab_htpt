# Lab 01: Architecting Latency Hiding

Lab cho môn Hệ thống phân tán: form đăng ký tương tác và benchmark so sánh
validation tại server (A) với client (B), theo slide 21 của `Lect01_Overview.pdf`.
Server/proxy dùng Python; trình duyệt và client Node.js tải module JavaScript
qua HTTP một lần rồi thực thi để kiểm tra dữ liệu cục bộ.

## Mở form đăng ký trên web

Cần **Python 3.11+**, **[uv](https://docs.astral.sh/uv/getting-started/installation/)**
trong `PATH`; form web không cần Node.js. Bản nộp không kèm môi trường `.venv`
hay cache. Khi chạy, uv tự tạo lại môi trường và cài thư viện theo `uv.lock`
(cần kết nối mạng nếu máy chưa có các thư viện trong cache). Tại thư mục `lab_lect1`:

```powershell
uv run python -m latency_lab.web
```

Mở **http://127.0.0.1:3000/** trên trình duyệt. Lệnh tự khởi động server **3001**
và proxy **3000**, giữ dịch vụ tới khi nhấn **Ctrl+C**, sau đó dọn tiến trình và
giải phóng cổng. Thoát do Ctrl+C trả mã **130**, lỗi trả **1**.

Kịch bản trình bày:

1. Giữ **A/server**, **RTT 1000 ms**; chọn mẫu **Email sai** rồi đăng ký.
   Server trả **422** sau khoảng một giây độ trễ mô phỏng.
2. Chuyển sang **B/client**, đăng ký lại dữ liệu sai. Lỗi được phản hồi tại chỗ
   với **0 request đăng ký**; đối chiếu thời gian A/B trong bảng kết quả.
3. Chọn mẫu **Email hợp lệ**, đăng ký nhận **201**; gửi lại cùng email nhận **409**.
   Mẫu **Email trùng** dùng `taken@example.test` luôn có sẵn sau khi reset.
4. Dùng **Đặt lại dữ liệu demo** để bắt đầu lại; thử các RTT còn lại ở cả hai chế độ.

Form có họ tên, email, mật khẩu, xác nhận mật khẩu; báo lỗi cạnh từng trường.
Hiển thị thời gian phản hồi, số request đăng ký, HTTP/local, chế độ và RTT.
Bảng giữ tối đa **12 lần thử** trong bộ nhớ trang, không lưu mật khẩu.
Kho đăng ký ở RAM, **không tự reset trước mỗi lần thao tác trên form**. Nút reset
xóa đăng ký mới, giữ email trùng mẫu và bảng kết quả để đối chiếu.

A/server dùng `novalidate` để trình duyệt không tự chặn dữ liệu sai trước khi gửi.
B/client tải `/shared/validation.mjs` qua HTTP và thực thi trong trình duyệt.
Nếu tải module thất bại, trang thông báo và chỉ cho dùng A/server.
Form khóa thao tác khi gửi/reset, timeout sau 10 giây và không tự gửi lại POST khi
lỗi mạng vì server có thể đã xử lý đăng ký. Server luôn kiểm tra lại dữ liệu.

Thời gian trên form dùng `performance.now()` trong **trình duyệt**, không tính tải
trang, tải module hay reset. Request chỉ đếm POST đăng ký. Các lần thao tác này
hiển thị riêng trên trang, không trộn vào báo cáo benchmark Node.js.

Đổi cổng nếu cần:

```powershell
uv run python -m latency_lab.web --server-port 3101 --proxy-port 3100
```

## Chạy benchmark tự động

Benchmark cần thêm **Node.js 20+** trong `PATH`. **Dừng form web bằng Ctrl+C trước
khi chạy benchmark với cổng mặc định**; chạy lần lượt để tránh tranh cổng và reset
ảnh hưởng kết quả. uv tự chuẩn bị môi trường Python ở lần chạy đầu tiên.

```powershell
uv run python -m latency_lab.demo
```

Lệnh tự chuẩn bị môi trường Python, khởi động server **3001**, proxy **3000** và
client Node.js; chạy **120 lượt** rồi xuất báo cáo vào `reports/demo-5/`. Thời gian
dự kiến **45–60 giây**, gồm 42,5 giây độ trễ mô phỏng. Kết thúc dừng các tiến trình.
Bản nộp chỉ kèm bộ báo cáo 120 lượt trong `reports/demo-5/`.

Thu nhiều mẫu hơn cho báo cáo (**720 lượt**, dự kiến **4–5 phút**):

```powershell
uv run python -m latency_lab.demo --iterations 30 --output-dir reports/benchmark-30
```

Slide 21 không bắt buộc số lần lặp; số 30 là lựa chọn thu mẫu của dự án.

Nhấn **Ctrl+C** để dừng sớm: chương trình dọn tiến trình, trả mã **130** và không
xuất báo cáo từ phiên chưa hoàn tất. Thành công trả **0**; lỗi trả mã khác **0**.
Cổng bận được phát hiện trước khi khởi động dịch vụ.

Chạy thử **24 lượt** vào thư mục riêng:

```powershell
uv run python -m latency_lab.demo --iterations 1 --output-dir reports/smoke
```

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `--iterations` | `5` | Số lượt đo mỗi nhóm, phải lớn hơn 0 |
| `--output-dir` | `reports/demo-5/` | Thư mục chứa CSV, JSON và Markdown |
| `--server-port` | `3001` | Cổng server |
| `--proxy-port` | `3000` | Cổng proxy |

Cổng phải khác nhau và thuộc 1–65535. Các tùy chọn demo chỉ lấy từ dòng lệnh;
`--help` hiển thị trợ giúp. Mỗi lần chạy ghi lại báo cáo trong thư mục đầu ra đã
chọn, nên dùng thư mục riêng nếu cần giữ kết quả trước.

## Kịch bản và yêu cầu bài lab

Ma trận mặc định gồm **4 RTT × 3 tình huống × 2 chế độ × 5 lượt**. Các mốc RTT là
**0, 200, 500, 1000 ms**; A/server gửi dữ liệu lên server để validation, còn
B/client validation định dạng trước khi truyền.

| Tình huống | A/server | B/client |
|---|---|---|
| Email sai `broken` | 1 request, **422**, chịu RTT | **0 request**, lỗi local |
| Email mới `bench-valid@example.test` | 1 request, **201**, chịu RTT | 1 request, **201**, chịu RTT |
| Email trùng `taken@example.test` | 1 request, **409**, chịu RTT | 1 request, **409**, chịu RTT |

Benchmark reset kho RAM trước mỗi lượt để A/B có cùng điều kiện; email trùng luôn có sẵn.
Server validation lại và quyết định đăng ký. Mật khẩu mẫu được che trong terminal
và không lưu vào kho đăng ký hay báo cáo.

| Nhiệm vụ slide 21 | Bằng chứng |
|---|---|
| Task 1: server-side registration form | Form web nhận dữ liệu người dùng; A/server nhận lỗi 422 sau round-trip |
| Task 2: ship JavaScript to the client | Trình duyệt và Node.js thực thi module tải từ server; lỗi định dạng không gửi request đăng ký |
| Task 3: measure and map | Đo median/P95, request, byte body và liên hệ tám giả định sai |

## Kết quả và phương pháp đo

- `reports/demo-5/benchmark.csv`: **120 dòng dữ liệu** từng lượt đo.
- `reports/demo-5/summary.json`: **24 nhóm**, mỗi nhóm 5 mẫu, median/P95 và tổng request/byte.
- `reports/demo-5/analysis.md`: so sánh A/B và phân tích tám giả định sai của Peter Deutsch.

Ma trận mặc định có **100 request đăng ký**, **20 lỗi local**. Health check, tải
module và reset không được tính vào số request đăng ký.

`feedback_ms` dùng `performance.now()` tại Node.js, từ trước validation đến khi
có lỗi local hoặc đọc và phân tích xong JSON response. Khởi động, tải module,
reset và trao đổi JSON Lines với Python nằm ngoài khoảng đo. Median/P95 dùng
**nearest-rank**; `http_status` trống trong CSV nghĩa là lỗi local.

Với **1–19 mẫu/nhóm, P95 chính là mẫu lớn nhất**. 5 mẫu phù hợp demo cơ chế nhưng
chưa đủ kết luận chắc về độ trễ đuôi. Dùng `--iterations 30` để thu nhiều số liệu
hơn; 30 mẫu cũng không bảo đảm độ tin cậy thống kê tuyệt đối.

Proxy chia RTT thành hai nửa trước request và response, chỉ áp dụng cho
`POST /api/register`. Mô phỏng localhost không đại diện cho mất gói, jitter hay
băng thông WAN. Byte đo là body UTF-8, không gồm header/TLS và tải module ban đầu.

Local validation giảm tác động của **Latency is zero**, **Bandwidth is infinite**
và **Transport cost is zero**. Các giả định về reliability, security,
heterogeneity, topology và administrator được giải thích trong báo cáo.

## Mã nguồn và kiểm thử

`latency_lab/web.py` điều phối chế độ form; `web/` chứa HTML/CSS/JavaScript thuần.
`latency_lab/demo.py` điều phối phép đo; `scenarios.py` khai báo ma trận dùng chung.
Các module server, proxy, client, processes, store, validation và reporting đảm
nhiệm từng phần của demo. `shared/validation.mjs` được phân phối xuống client;
`test/` chứa pytest và dữ liệu validation dùng chung.

| Endpoint nội bộ | Hành vi |
|---|---|
| `GET /` | Form đăng ký tiếng Việt |
| `GET /app.js`, `GET /styles.css` | JavaScript và CSS của form |
| `GET /api/health` | Trạng thái server và số đăng ký |
| `GET /shared/validation.mjs` | Module JavaScript, MIME `text/javascript` |
| `POST /api/register` | JSON đăng ký; **201**, **422/VALIDATION_ERROR**, **409/EMAIL_EXISTS** |
| `POST /api/test/reset` | Web/benchmark bật để reset kho demo; tắt khi chạy server độc lập |

Server dùng một worker, body đăng ký tối đa **16 KiB**. Hai phía tính độ dài theo
UTF-16: họ tên 2–80, mật khẩu 8–64, email tối đa 254; xác nhận mật khẩu phải khớp.
Đường dẫn không tồn tại trả 404, gọi sai phương thức trên endpoint tồn tại trả 405.

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Kiểm thử bao phủ API, proxy, validation Python/JavaScript, tải module qua HTTP,
độ trễ A/B, thống kê báo cáo, cấu hình CLI, lỗi mạng và dọn tiến trình khi ngắt demo.

## Đối chiếu yêu cầu chuyên cần

Xem [sơ đồ, giao diện HTTP, kiểm tra chống giả mạo và lời trình bày](ARCHITECTURE.md), [kết quả test](reports/tests.txt) và [trace benchmark](reports/benchmark-trace.txt). Chạy từ bản sạch bằng `uv sync --frozen --python 3.12` rồi dùng các lệnh trên.
