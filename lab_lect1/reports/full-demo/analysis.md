# Lab 01: Architecting Latency Hiding - kết quả CLI

## Đối chiếu slide 21

| Nhiệm vụ | Bằng chứng |
|---|---|
| Task 1: server-side registration | A/server gửi dữ liệu sai qua HTTP; server trả 422 sau round-trip. Form đăng ký được biểu diễn bằng dữ liệu mẫu trong terminal. |
| Task 2: ship JavaScript to the client | Client Node.js tải validation.mjs một lần qua proxy rồi thực thi cục bộ; B/client chặn lỗi định dạng với 0 request đăng ký. |
| Task 3: measure and map | CSV chứa từng lượt, JSON/Markdown tổng hợp median, P95, request, byte và liên hệ tám giả định sai bên dưới. |

## Phương pháp đo

Ma trận: 4 RTT × 3 tình huống × 2 chế độ × 30 lượt = **720 lượt**. Tổng **600 request đăng ký**. Server/proxy Python chạy thành các tiến trình riêng; một client Node.js dùng suốt phiên. RTT được chia đều trước request và trước response. Reset kho dữ liệu trước mỗi lượt.

`feedback_ms` dùng `performance.now()` trong Node.js từ lúc xử lý dữ liệu đến khi có kết quả validation local hoặc đọc xong và phân tích JSON response. Không tính khởi động, tải module, reset, trao đổi JSON Lines với Python hoặc in terminal. Median/P95 dùng nearest-rank. `http_status` trống trong CSV nghĩa là lỗi local.

## Chênh lệch A/B với dữ liệu sai định dạng

| RTT ms | A/server median ms | B/client median ms | Tiết kiệm ms | Request A/B |
|---:|---:|---:|---:|---:|
| 0 | 3.988 | 0.006 | 3.982 | 30 / 0 |
| 200 | 217.854 | 0.003 | 217.850 | 30 / 0 |
| 500 | 518.883 | 0.004 | 518.879 | 30 / 0 |
| 1000 | 1019.285 | 0.006 | 1019.279 | 30 / 0 |

Dữ liệu hợp lệ (201) và email trùng (409) vẫn cần server trong cả hai chế độ. Local validation chỉ rút ngắn phản hồi cho lỗi định dạng; không làm mạng nhanh hơn hay thay thế quyết định nghiệp vụ tại server.

## Toàn bộ 24 nhóm đo

```text
RTT ms | Tình huống      | Mode     | n   | Median ms | P95 ms    | Req | HTTP  | Check
-------+----------------+----------+-----+-----------+-----------+-----+-------+------
     0 | invalid_format | A/server |  30 |     3.988 |     6.145 |  30 | 422   | PASS
     0 | invalid_format | B/client |  30 |     0.006 |     0.078 |   0 | local | PASS
     0 | valid          | A/server |  30 |     3.501 |     5.167 |  30 | 201   | PASS
     0 | valid          | B/client |  30 |     3.598 |     5.066 |  30 | 201   | PASS
     0 | duplicate      | A/server |  30 |     3.512 |     5.319 |  30 | 409   | PASS
     0 | duplicate      | B/client |  30 |     3.845 |     5.150 |  30 | 409   | PASS
   200 | invalid_format | A/server |  30 |   217.854 |   225.713 |  30 | 422   | PASS
   200 | invalid_format | B/client |  30 |     0.003 |     0.011 |   0 | local | PASS
   200 | valid          | A/server |  30 |   218.338 |   222.053 |  30 | 201   | PASS
   200 | valid          | B/client |  30 |   217.902 |   225.872 |  30 | 201   | PASS
   200 | duplicate      | A/server |  30 |   219.193 |   222.988 |  30 | 409   | PASS
   200 | duplicate      | B/client |  30 |   220.228 |   227.430 |  30 | 409   | PASS
   500 | invalid_format | A/server |  30 |   518.883 |   526.363 |  30 | 422   | PASS
   500 | invalid_format | B/client |  30 |     0.004 |     0.008 |   0 | local | PASS
   500 | valid          | A/server |  30 |   520.305 |   527.022 |  30 | 201   | PASS
   500 | valid          | B/client |  30 |   519.849 |   529.656 |  30 | 201   | PASS
   500 | duplicate      | A/server |  30 |   520.909 |   541.788 |  30 | 409   | PASS
   500 | duplicate      | B/client |  30 |   523.595 |   538.537 |  30 | 409   | PASS
  1000 | invalid_format | A/server |  30 |  1019.285 |  1041.925 |  30 | 422   | PASS
  1000 | invalid_format | B/client |  30 |     0.006 |     0.019 |   0 | local | PASS
  1000 | valid          | A/server |  30 |  1025.843 |  1037.068 |  30 | 201   | PASS
  1000 | valid          | B/client |  30 |  1025.555 |  1030.518 |  30 | 201   | PASS
  1000 | duplicate      | A/server |  30 |  1019.557 |  1027.475 |  30 | 409   | PASS
  1000 | duplicate      | B/client |  30 |  1015.690 |  1028.978 |  30 | 409   | PASS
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

Mô phỏng localhost không đại diện cho WAN thực, packet loss, jitter, TLS hoặc giới hạn băng thông. Byte là body UTF-8 được gửi/nhận, không gồm header, TLS, health check, reset hay tải module ban đầu. Thời gian và byte tải module được loại khỏi từng lượt; chúng vẫn là chi phí khởi tạo thực tế.
