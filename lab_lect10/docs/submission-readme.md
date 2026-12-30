# Lab 10 - Secure Group Multicast & ABAC Policy Simulator

Bài theo slide 36-40, trang PDF 41-45. Python **3.12+**.

## Cài và chạy

Mở PowerShell ngay trong thư mục bộ nộp:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m secure_group_lab
```

Linux/macOS dùng `python3 -m venv .venv` và `.venv/bin/python` tương ứng.
Nếu Python hiện tại đã có dependency, chạy `python -m secure_group_lab`.

Demo tự chạy và kết thúc, gồm ba phần để giải thích trong 2-3 phút:

1. LKH và AES-256-GCM: N=8, h=3, Join 3 block, Leave 6 block mã hóa thật;
   đúng plaintext ở 8/8 rồi 7/7 client.
2. Bảo mật: Client_3 không đọc được tin trước Join; Client_7 không đọc được
   tin sau Leave dù có sáu block rekey.
3. ABAC: Publisher, Action=MULTICAST, giờ 08:00-18:00. Có ALLOW, sai role,
   sai action và ngoài giờ đều DENY.

Giờ kiểm thử phía server là **10:00 UTC+7**; ca ngoài giờ dùng cụm riêng lúc
19:00. Kết quả mới nằm trong `runs/<thời-điểm>/summary.txt`, `console.txt`,
`summary.json` và trace. Cuối console in đường dẫn `summary.txt` để mở.
Exit code: thành công 0, thất bại 1, Ctrl+C 130.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Chạy thêm các tình huống mở rộng:
`python -m secure_group_lab demo --scenario all`.

## Tài liệu và bằng chứng

- [Báo cáo thiết kế](BaoCao_Lab10.pdf)
- [Lời trình bày 2-3 phút](HUONG_DAN_TRINH_BAY.md)
- [Console mẫu đã chạy](evidence/console.txt)
- [Kết quả ngắn](evidence/summary.txt)
- [Kết quả chi tiết](evidence/summary.json)
- [Kiểm chứng source](evidence/verification.json)
- [Output tests](evidence/tests.txt)

Bộ cuối kèm `evidence/standalone-verification.json` ghi kết quả chạy trong
venv sạch. `SHA256SUMS.json` ghi hash các tệp bàn giao. Nộp nguyên thư mục này.

## Đối chiếu khi trình bày giữa kỳ

1. Đếm một Key Server và tám client trong kết quả khởi động. Client_3 tham gia nhận khóa theo đường lên gốc. Client_7 rời nhóm khiến server thay khóa trên đường tương ứng.
2. So sánh 3 block Join với 6 block Leave. Khi tăng N từ 8 lên 16, 32, 64, số block Join lần lượt là 3, 4, 5, 6 và Leave là 6, 8, 10, 12. Đây là số block logic. Tổng dữ liệu khóa Join tăng theo bình phương chiều cao cây và số kết nối nhận batch tăng theo số thành viên.
3. Chỉ ra hai dòng InvalidTag và bốn quyết định ABAC. Giữ nguyên giờ 10:00 để so sánh vai trò và hành động, rồi đổi sang 19:00 để cô lập điều kiện thời gian.
