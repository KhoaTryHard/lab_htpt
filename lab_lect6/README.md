# Lab 06 · Quorum cho kho key-value

Python 3.12, chỉ thư viện chuẩn. Mở terminal trong thư mục này.

```powershell
python -m replication_lab
python -m replication_lab validate --n 5 --nr 3 --nw 3
python -m replication_lab simulate --n 6 --nr 3 --nw 4
python -m replication_lab demo --scenario all
python -m unittest discover -s tests -v
```

Lệnh đầu chạy đủ bảy kịch bản. Thay all bằng tên ở bảng để trình bày một tình huống. validate trả mã 2 nếu cấu hình sai. simulate cho phép đặt số replica phù hợp bộ nhớ máy.

## Gifford và giao của các tập phiếu (45%)

```text
CLI → Policy(N, NR, NW) → Store (coordinator)
                               ├── S1  {key → version, value}
                               ├── S2  {key → version, value}
                               └── … SN
```

Mỗi replica có một phiếu. NR và NW là số nguyên từ 1 tới N. Nếu NR + NW > N, tập đọc và tập ghi buộc phải chung ít nhất một replica. Nếu 2 × NW > N, hai tập ghi không thể rời nhau. Trường hợp bằng nhau vẫn cho phép chọn hai tập rời nhau nên phải bị loại.

Coordinator tuần tự hóa lệnh. PUT kiểm tra đủ NW node đang hoạt động trước khi tăng phiên bản và cập nhật đúng NW bản sao. GET lấy NR phản hồi, bỏ qua bản chưa có khóa, chọn version lớn nhất. Nếu mọi phản hồi đều trống thì khóa chưa tồn tại. Khi thiếu phiếu, cả hai lệnh báo lỗi. N luôn tính cả node đã dừng.

## Đánh đổi và sự cố (35%)

| Kịch bản | NR/NW với N=5 | Điều cần quan sát |
|---|---|---|
| read-heavy | 1/5 | Đọc cần một phiếu. Chỉ một node hỏng cũng chặn ghi. |
| balanced | 3/3 | Cả hai thao tác chịu được hai node hỏng. |
| write-heavy | 5/3 | Ghi chỉ cần đa số tối thiểu. Đọc đợi đủ năm node. |
| no-overlap | 2/3 | 2+3=5 nên đọc có thể bỏ sót lần ghi. |
| no-majority | 4/2 | 4+2>5 nhưng hai tập ghi có thể rời nhau. |
| two-down | 3/3 | S1, S2 dừng. Ghi Bob trên S3–S5 rồi phục hồi từng node bằng quorum đọc. |
| three-down | 3/3 | Chỉ còn hai phiếu. Từ chối đọc và ghi. S3 khởi động lại, Alice vẫn ở v1. |

Với NW=3,4,5 có lần lượt 3,4,5 lựa chọn NR hợp lệ. Bộ test duyệt 25 cặp, kiểm tra giao bằng các tập node cụ thể và đối chiếu 321 tổ hợp đọc/ghi của 12 chính sách hợp lệ. Có kiểm tra N chẵn, N lẻ, trùng phiếu và dữ liệu cũ. So sánh 5/3 với 3/3 cho thấy cùng chi phí ghi tối thiểu, 5/3 đòi thêm phiếu đọc. Đây là so sánh số phiếu, không đo tốc độ mạng.

## Trình bày và trace (20%)

1. Chạy demo. Ở balanced, S5 và S4 chưa có khóa, S3 trả v1 nên GET vẫn trả Alice.
2. Chạy `python -m replication_lab validate --n 5 --nr 4 --nw 2` để giải thích vì sao chỉ kiểm tra tổng phiếu là chưa đủ.
3. Chỉ vào CRASH, REPAIR và RESTART trong [trace thực tế](evidence/trace.txt). So sánh thiếu quorum với không tìm thấy khóa. Mở [kết quả test](evidence/tests.txt).

Mô hình một tiến trình, không dùng mạng. Crash làm node tạm ngừng phản hồi, dữ liệu trong RAM được giữ khi restart. Repair cần đủ NR node còn sống để sao chép lại các phiên bản mới nhất. Không mô phỏng ghi đồng thời, phân hoạch hoặc mất ổ đĩa.
