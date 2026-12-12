# Lab 01: Architecting Latency Hiding - CLI

Demo client/server chạy hoàn toàn trong terminal. Backend và proxy dùng Python;
client dùng JavaScript chạy bằng Node.js. Client tải mã validation từ server một
lần rồi kiểm tra dữ liệu cục bộ, bám yêu cầu JavaScript trên slide 21 của
`Lect01_Overview.pdf`.

## Chạy toàn bộ lab bằng đúng một lệnh

Cần **Python 3.11+**, **[uv](https://docs.astral.sh/uv/getting-started/installation/)**
và **Node.js 20+** trong `PATH`. Tại thư mục `lab_lect1`, chạy:

```powershell
uv run python -m latency_lab.demo
```

`uv run` tự đồng bộ môi trường Python theo `uv.lock` ở lần chạy đầu. Lệnh tự:

1. Kiểm tra Node.js và cổng, khởi động server **3001** cùng proxy **3000**.
2. Tải `/shared/validation.mjs` qua proxy và thực thi tại client Node.js.
3. Chạy **720 lượt**: 4 RTT × 3 tình huống × 2 chế độ × 30 lượt.
4. In tiến độ, bảng **24 nhóm** với median/P95, request, HTTP status và PASS.
5. Xuất CSV/JSON/Markdown vào `reports/`, dừng server, proxy và Node rồi tự thoát.

Thời gian dự kiến **4–5 phút**; riêng tổng độ trễ mô phỏng đã là 255 giây.
Không cần mở trình duyệt, cài Chromium, chạy `npm ci` hay nhập thêm lệnh.
Mật khẩu mẫu được che khi in terminal và không lưu vào kho đăng ký/báo cáo.

Nhấn **Ctrl+C** để dừng sớm: các tiến trình được dọn, mã thoát **130**, không xuất
báo cáo từ phiên chưa hoàn tất. Thành công trả **0**; lỗi trả mã khác **0** và
thông báo nguyên nhân. Cổng bận sẽ được báo lỗi trước khi khởi động dịch vụ.

## Đối chiếu yêu cầu trong slide

Slide 21 nêu ba nhiệm vụ; file slide không có bảng phân bổ điểm cụ thể.

| Nhiệm vụ | Cách thực hiện trong CLI | Kết quả cần quan sát |
|---|---|---|
| Task 1: server-side registration, quan sát round-trip khi dữ liệu sai | A/server gửi dữ liệu đăng ký đến server qua proxy RTT; dữ liệu mẫu thay cho các ô nhập form | Email `broken` nhận HTTP **422**, thời gian tăng theo RTT |
| Task 2: ship JavaScript to the client, validation trước khi truyền | B/client tải module JavaScript từ server một lần, kiểm tra tại Node.js trước request | Email `broken` phản hồi local, **0 request đăng ký**, không chịu RTT |
| Task 3: đo chênh lệch và liên hệ 8 giả định sai | Ma trận A/B, thống kê median/P95, số request và byte body | Bảng kết quả trên terminal và `reports/analysis.md` |

Form đăng ký được biểu diễn bằng cùng một bộ dữ liệu trong hai chế độ:

| Trường | Giá trị |
|---|---|
| `fullName` | `Nguyễn Văn A` |
| `email` | `broken`, `bench-valid@example.test` hoặc `taken@example.test` |
| `password` / `confirmPassword` | Cùng mật khẩu mẫu dài 9 ký tự; terminal in `********` |

| Tình huống | A/server | B/client |
|---|---|---|
| Sai định dạng | 1 request, **422**, chịu RTT | **0 request**, lỗi local ngay |
| Email mới hợp lệ | 1 request, **201**, chịu RTT | 1 request, **201**, chịu RTT |
| Email đã tồn tại | 1 request, **409**, chịu RTT | 1 request, **409**, chịu RTT |

Reset kho trước mỗi lượt để hai chế độ dùng cùng điều kiện. Email
`taken@example.test` luôn có sẵn. Server luôn validation lại và kiểm tra trùng;
validation client không thay thế quyết định nghiệp vụ hoặc bảo mật tại server.

## Kết quả và cách đo

- `reports/benchmark.csv`: **720 dòng dữ liệu**, mỗi dòng có RTT, tình huống,
  chế độ, lần lặp, `feedback_ms`, request, byte body, outcome, `http_status`, `code`.
- `reports/summary.json`: **24 nhóm**, mỗi nhóm 30 mẫu, median/P95, tổng request,
  byte body, outcome và HTTP status.
- `reports/analysis.md`: phương pháp đo, chênh lệch A/B, đủ 24 nhóm, đối chiếu
  Task 1–3 và giải thích từng giả định sai trong tám giả định của Peter Deutsch.

Ma trận mặc định có **600 request đăng ký** và **120 lỗi local không gửi request**.
Health check, tải module và reset không nằm trong số request đăng ký.

`feedback_ms` đo bằng `performance.now()` ngay trong Node.js, bắt đầu trước
validation/serialization và kết thúc khi có lỗi local hoặc đã đọc, phân tích xong
JSON response. Khởi động tiến trình, tải module, reset, trao đổi JSON Lines với
Python và in terminal nằm ngoài khoảng đo. Median/P95 dùng **nearest-rank**.
`http_status` trống trong CSV biểu thị không có HTTP response vì lỗi local.

Proxy chia RTT thành hai nửa trước request và response; chỉ trì hoãn
`POST /api/register`. Các mốc **0/200/500/1000 ms** mô phỏng độ trễ mạng,
không mô phỏng mất gói, jitter hay băng thông WAN. Byte đo chỉ là body UTF-8;
không gồm header/TLS và chi phí tải JavaScript ban đầu. Số đo CLI không được
so sánh trực tiếp với số đo DOM của phiên bản web cũ.

Local validation giảm tác động của **Latency is zero**, **Bandwidth is infinite**
và **Transport cost is zero**. Năm giả định về reliability, security,
heterogeneity, topology và administrator vẫn cần cơ chế riêng; báo cáo giải thích
cụ thể từng giả định.

## Tùy chọn và kiểm thử

Chạy nhanh 24 lượt vào thư mục riêng:

```powershell
uv run python -m latency_lab.demo --iterations 1 --output-dir reports/smoke
```

Các tham số `--iterations`, `--output-dir`, `--server-port`, `--proxy-port`
ưu tiên hơn biến môi trường tương ứng: `BENCH_ITERATIONS`, `BENCH_OUTPUT_DIR`,
`SERVER_PORT`, `PROXY_PORT`. `--iterations` là số mẫu **mỗi nhóm**, mặc định 30.
`--help` hiển thị trợ giúp. Cổng phải khác nhau, thuộc 1–65535.

`uv run python -m latency_lab.benchmark` gọi cùng bộ chạy, mặc định dùng cổng
**3101/3100**. Không chạy hai phiên cùng cổng/thư mục kết quả đồng thời.
`RTT_MS` là mặc định proxy, phải hữu hạn và không âm; trong ma trận, header
`x-lab-rtt` của từng lượt luôn ghi đè bằng mốc 0/200/500/1000.
Demo/benchmark cần reset nên `ALLOW_TEST_RESET` phải để mặc định hoặc bằng `1`.

```powershell
uv run pytest
uv run ruff check .
```

Kiểm thử gồm API, proxy, validation Python/JavaScript, client CLI qua HTTP thật,
module thực sự tải từ server, số request/byte, độ trễ, lỗi mạng và gửi lại,
cấu hình/runtime, dọn tiến trình và ngắt demo. Không có kiểm thử trình duyệt.

## Cấu trúc và API

`latency_lab/` chứa server, proxy, quản lý tiến trình, client Node.js và cầu nối
JSON Lines, bộ chạy và reporting. `shared/validation.mjs` là mã JavaScript được
phân phối xuống client. `test/` chứa pytest và dữ liệu validation chung.
Node.js chỉ dùng thư viện chuẩn; `package.json` giữ các lệnh npm gọi sang Python
như `npm run demo`, `npm test`, `npm run bench` để tiện dùng lại.

| Endpoint | Hành vi |
|---|---|
| `GET /api/health` | Trả trạng thái và số đăng ký hiện có |
| `GET /shared/validation.mjs` | Module JavaScript, MIME `text/javascript` |
| `POST /api/register` | JSON `fullName`, `email`, `password`, `confirmPassword`; **201**, **422/VALIDATION_ERROR**, **409/EMAIL_EXISTS** |
| `POST /api/test/reset` | Chỉ bật khi `ALLOW_TEST_RESET=1`; chạy server riêng mặc định tắt |
| `GET /api/lab-config` | Proxy trả RTT mặc định |

Chạy riêng server/proxy khi cần kiểm tra API: `uv run python -m latency_lab.server`
và `uv run python -m latency_lab.proxy`. Server dùng một worker, kho RAM được
khởi tạo lại khi khởi động. Body đăng ký tối đa **16 KiB**. Quy tắc validation
hai phía giữ độ dài theo UTF-16: họ tên 2–80, mật khẩu 8–64, email tối đa 254,
xác nhận mật khẩu phải khớp. Không lưu mật khẩu.
