# Lab 01: Architecting Latency Hiding - kết quả CLI

## Đối chiếu slide 21

| Nhiệm vụ | Bằng chứng |
|---|---|
| Task 1: server-side registration | A/server gửi dữ liệu sai qua HTTP; server trả 422 sau round-trip. Form đăng ký được biểu diễn bằng dữ liệu mẫu trong terminal. |
| Task 2: ship JavaScript to the client | Client Node.js tải validation.mjs một lần qua proxy rồi thực thi cục bộ; B/client chặn lỗi định dạng với 0 request đăng ký. |
| Task 3: measure and map | CSV chứa từng lượt, JSON/Markdown tổng hợp median, P95, request, byte và liên hệ tám giả định sai bên dưới. |

Slide không cung cấp bảng phân bổ điểm. Đây là bản chuyển cách trình diễn sang CLI theo ba nhiệm vụ, không phải cam kết điểm số.

## Phương pháp đo

Ma trận: 4 RTT × 3 tình huống × 2 chế độ × 30 lượt = **720 lượt**. Tổng **600 request đăng ký**. Server/proxy Python chạy thành các tiến trình riêng; một client Node.js dùng suốt phiên. RTT được chia đều trước request và trước response. Reset kho dữ liệu trước mỗi lượt.

`feedback_ms` dùng `performance.now()` trong Node.js từ lúc xử lý dữ liệu đến khi có kết quả validation local hoặc đọc xong và phân tích JSON response. Không tính khởi động, tải module, reset, trao đổi JSON Lines với Python hoặc in terminal. Median/P95 dùng nearest-rank. `http_status` trống trong CSV nghĩa là lỗi local.

## Chênh lệch A/B với dữ liệu sai định dạng

| RTT ms | A/server median ms | B/client median ms | Tiết kiệm ms | Request A/B |
|---:|---:|---:|---:|---:|
| 0 | 5.875 | 0.014 | 5.861 | 30 / 0 |
| 200 | 214.831 | 0.008 | 214.823 | 30 / 0 |
| 500 | 523.722 | 0.006 | 523.717 | 30 / 0 |
| 1000 | 1020.298 | 0.007 | 1020.292 | 30 / 0 |

Dữ liệu hợp lệ (201) và email trùng (409) vẫn cần server trong cả hai chế độ. Local validation chỉ rút ngắn phản hồi cho lỗi định dạng; không làm mạng nhanh hơn hay thay thế quyết định nghiệp vụ tại server.

## Toàn bộ 24 nhóm đo

```text
RTT ms | Tình huống      | Mode     | n   | Median ms | P95 ms    | Req | HTTP  | Check
-------+----------------+----------+-----+-----------+-----------+-----+-------+------
     0 | invalid_format | A/server |  30 |     5.875 |     9.016 |  30 | 422   | PASS
     0 | invalid_format | B/client |  30 |     0.014 |     0.061 |   0 | local | PASS
     0 | valid          | A/server |  30 |     5.565 |     6.960 |  30 | 201   | PASS
     0 | valid          | B/client |  30 |     5.659 |     7.312 |  30 | 201   | PASS
     0 | duplicate      | A/server |  30 |     7.264 |    11.000 |  30 | 409   | PASS
     0 | duplicate      | B/client |  30 |     7.800 |    10.195 |  30 | 409   | PASS
   200 | invalid_format | A/server |  30 |   214.831 |   229.526 |  30 | 422   | PASS
   200 | invalid_format | B/client |  30 |     0.008 |     0.013 |   0 | local | PASS
   200 | valid          | A/server |  30 |   214.823 |   226.459 |  30 | 201   | PASS
   200 | valid          | B/client |  30 |   214.493 |   216.927 |  30 | 201   | PASS
   200 | duplicate      | A/server |  30 |   214.273 |   228.480 |  30 | 409   | PASS
   200 | duplicate      | B/client |  30 |   214.971 |   228.885 |  30 | 409   | PASS
   500 | invalid_format | A/server |  30 |   523.722 |   527.219 |  30 | 422   | PASS
   500 | invalid_format | B/client |  30 |     0.006 |     0.013 |   0 | local | PASS
   500 | valid          | A/server |  30 |   525.843 |   527.926 |  30 | 201   | PASS
   500 | valid          | B/client |  30 |   521.748 |   525.882 |  30 | 201   | PASS
   500 | duplicate      | A/server |  30 |   523.442 |   526.660 |  30 | 409   | PASS
   500 | duplicate      | B/client |  30 |   524.479 |   529.174 |  30 | 409   | PASS
  1000 | invalid_format | A/server |  30 |  1020.298 |  1026.983 |  30 | 422   | PASS
  1000 | invalid_format | B/client |  30 |     0.007 |     0.013 |   0 | local | PASS
  1000 | valid          | A/server |  30 |  1019.710 |  1028.085 |  30 | 201   | PASS
  1000 | valid          | B/client |  30 |  1018.375 |  1028.341 |  30 | 201   | PASS
  1000 | duplicate      | A/server |  30 |  1020.167 |  1033.560 |  30 | 409   | PASS
  1000 | duplicate      | B/client |  30 |  1018.570 |  1027.170 |  30 | 409   | PASS
```

## Liên hệ 8 giả định sai của Peter Deutsch

| Giả định sai | Mức tác động của local validation | Giải thích |
|---|---|---|
| The network is reliable | Chưa giải quyết | Mất mạng vẫn làm đăng ký thất bại. |
| The network is secure | Chưa giải quyết | Server luôn validation lại; local validation không thay thế TLS, xác thực hay phân quyền. |
| The network is homogeneous | Chưa giải quyết | JSON/HTTP hỗ trợ giao tiếp; khác biệt nền tảng và quy tắc vẫn cần được kiểm thử. |
| The topology does not change | Chưa giải quyết | Không mô phỏng đổi tuyến hay đổi địa chỉ. |
| Latency is zero | Giảm tác động trực tiếp | Lỗi định dạng được phản hồi tại client, tránh một round-trip khi RTT tăng. |
| Bandwidth is infinite | Giảm tác động | Không gửi body đăng ký và không nhận body lỗi cho dữ liệu sai định dạng. |
| Transport cost is zero | Giảm tác động | Tránh request không cần thiết; chưa đo tiền, header/TLS hoặc chi phí tải module ban đầu. |
| There is one administrator | Chưa giải quyết | Không mô phỏng chính sách hay miền quản trị độc lập. |

## Giới hạn

Mô phỏng localhost không đại diện cho WAN thực, packet loss, jitter, TLS hoặc giới hạn băng thông. Byte là body UTF-8 được gửi/nhận, không gồm header, TLS, health check, reset hay tải module ban đầu. Thời gian và byte tải module được loại khỏi từng lượt; chúng vẫn là chi phí khởi tạo thực tế. Số đo CLI không so sánh trực tiếp với số đo DOM của phiên bản trình duyệt trước đây.
