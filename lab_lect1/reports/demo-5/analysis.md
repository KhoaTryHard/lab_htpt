# Lab 01: Architecting Latency Hiding - kết quả CLI

## Đối chiếu slide 21

| Nhiệm vụ | Bằng chứng |
|---|---|
| Task 1: server-side registration | A/server gửi dữ liệu sai qua HTTP; server trả 422 sau round-trip. Lệnh `uv run python -m latency_lab.web` mở form đăng ký tương tác trên trình duyệt để nhập dữ liệu và quan sát A/B. |
| Task 2: ship JavaScript to the client | Client Node.js tải validation.mjs một lần qua proxy rồi thực thi cục bộ; form web cũng tải module này qua HTTP. B/client chặn lỗi định dạng với 0 request đăng ký. |
| Task 3: measure and map | CSV chứa từng lượt, JSON/Markdown tổng hợp median, P95, request, byte và liên hệ tám giả định sai bên dưới. |

## Phương pháp đo

Ma trận: 4 RTT × 3 tình huống × 2 chế độ × 5 lượt = **120 lượt**. Tổng **100 request đăng ký**. Server/proxy Python chạy thành các tiến trình riêng; một client Node.js dùng suốt phiên. RTT được chia đều trước request và trước response. Reset kho dữ liệu trước mỗi lượt.

`feedback_ms` dùng `performance.now()` trong Node.js từ lúc xử lý dữ liệu đến khi có kết quả validation local hoặc đọc xong và phân tích JSON response. Không tính khởi động, tải module, reset, trao đổi JSON Lines với Python hoặc in terminal. Median/P95 dùng nearest-rank. `http_status` trống trong CSV nghĩa là lỗi local.

Mỗi nhóm có **5 mẫu**. Với 1–19 mẫu, P95 nearest-rank chính là mẫu lớn nhất; số mẫu ít chỉ phù hợp minh họa cơ chế, chưa đủ kết luận chắc về độ trễ đuôi. Có thể chạy `--iterations 30` để thu nhiều mẫu hơn; 30 mẫu cũng không bảo đảm độ tin cậy thống kê tuyệt đối.

Số đo trong báo cáo này đến từ Node.js. Form web đo từng lần gửi bằng `performance.now()` trong trình duyệt và hiển thị riêng trên trang; không trộn những lần thao tác bằng tay vào CSV/JSON của benchmark.

## Chênh lệch A/B với dữ liệu sai định dạng

| RTT ms | A/server median ms | B/client median ms | Tiết kiệm ms | Request A/B |
|---:|---:|---:|---:|---:|
| 0 | 9.062 | 0.048 | 9.014 | 5 / 0 |
| 200 | 222.348 | 0.009 | 222.339 | 5 / 0 |
| 500 | 529.301 | 0.010 | 529.291 | 5 / 0 |
| 1000 | 1025.994 | 0.013 | 1025.981 | 5 / 0 |

Dữ liệu hợp lệ (201) và email trùng (409) vẫn cần server trong cả hai chế độ. Local validation chỉ rút ngắn phản hồi cho lỗi định dạng; không làm mạng nhanh hơn hay thay thế quyết định nghiệp vụ tại server.

## Toàn bộ 24 nhóm đo

```text
RTT ms | Tình huống      | Mode     | n   | Median ms | P95 ms    | Req | HTTP  | Check
-------+----------------+----------+-----+-----------+-----------+-----+-------+------
     0 | invalid_format | A/server |   5 |     9.062 |    16.148 |   5 | 422   | PASS
     0 | invalid_format | B/client |   5 |     0.048 |     0.282 |   0 | local | PASS
     0 | valid          | A/server |   5 |     6.401 |     7.627 |   5 | 201   | PASS
     0 | valid          | B/client |   5 |     6.553 |     7.699 |   5 | 201   | PASS
     0 | duplicate      | A/server |   5 |     6.573 |     8.722 |   5 | 409   | PASS
     0 | duplicate      | B/client |   5 |     6.706 |     7.053 |   5 | 409   | PASS
   200 | invalid_format | A/server |   5 |   222.348 |   225.428 |   5 | 422   | PASS
   200 | invalid_format | B/client |   5 |     0.009 |     0.017 |   0 | local | PASS
   200 | valid          | A/server |   5 |   223.830 |   225.488 |   5 | 201   | PASS
   200 | valid          | B/client |   5 |   218.175 |   223.211 |   5 | 201   | PASS
   200 | duplicate      | A/server |   5 |   221.397 |   228.881 |   5 | 409   | PASS
   200 | duplicate      | B/client |   5 |   216.851 |   227.500 |   5 | 409   | PASS
   500 | invalid_format | A/server |   5 |   529.301 |   530.037 |   5 | 422   | PASS
   500 | invalid_format | B/client |   5 |     0.010 |     0.037 |   0 | local | PASS
   500 | valid          | A/server |   5 |   518.993 |   526.549 |   5 | 201   | PASS
   500 | valid          | B/client |   5 |   518.644 |   534.536 |   5 | 201   | PASS
   500 | duplicate      | A/server |   5 |   515.815 |   550.185 |   5 | 409   | PASS
   500 | duplicate      | B/client |   5 |   526.360 |   527.610 |   5 | 409   | PASS
  1000 | invalid_format | A/server |   5 |  1025.994 |  1029.720 |   5 | 422   | PASS
  1000 | invalid_format | B/client |   5 |     0.013 |     0.027 |   0 | local | PASS
  1000 | valid          | A/server |   5 |  1025.139 |  1026.156 |   5 | 201   | PASS
  1000 | valid          | B/client |   5 |  1025.111 |  1028.788 |   5 | 201   | PASS
  1000 | duplicate      | A/server |   5 |  1022.048 |  1027.665 |   5 | 409   | PASS
  1000 | duplicate      | B/client |   5 |  1022.450 |  1037.663 |   5 | 409   | PASS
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
