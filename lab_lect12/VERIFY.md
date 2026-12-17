---
schema_version: 2
status: PASS
environment: Windows 11, Python 3.12.10, Ruff 0.15.14
---

# Kiểm chứng Lab 12

Source được xác minh bằng hash trong [verification.json](docs/verification.json).
Thời điểm kiểm chứng và output đầy đủ có trong file đó và
[test-output.txt](docs/evidence/test-output.txt).

| Kiểm tra | Kết quả | Cách chạy lại |
|---|---|---|
| Ruff lint | PASS | `python -m ruff check dfs_lab tests tools` |
| Ruff format | PASS | `python -m ruff format --check dfs_lab tests tools` |
| Unittest | 35/35 PASS | `python -m unittest discover -s tests -v` |
| Demo TCP | PASS, 4 PID, 21 dòng | `python -m dfs_lab` |
| Bằng chứng sạch | 8 file; đủ console, summary, snapshot và trace | `python tools/verify.py` |
| Bộ nộp độc lập | Xem chứng nhận của chính bộ xuất | `python tools/verify_submission.py` |

Demo kiểm chứng FileHandle/VFS, WRITE buffer và CLOSE flush, stale read trong
TTL, OPEN kiểm tra attributes, READ sau TTL hủy cache, chia chunk và phục hồi
hai replica. Thiếu một replica hoặc thiếu kết quả sửa phải báo CHƯA ĐẠT.

Tests bổ sung kiểm tra client tương tác đọc UTF-8, worker tiếp tục sau request
lỗi, bước xuất không lưu file dư và không thay bằng chứng cũ nếu đầu vào thiếu.

[Chứng nhận bộ nộp](docs/submission-verification.json) được tạo sau khi chạy
tests và demo từ thư mục xuất bằng Python `-E -S -B`; đi kèm manifest SHA-256.
Source bị thay đổi sẽ bị phát hiện; `runs/` và cache do chạy demo được bỏ qua.
GitHub Actions chạy cùng lint, format check và unittest trên Windows/Linux.

Giới hạn: simulator localhost, metadata/cache ở RAM; tham khảo
[báo cáo thiết kế](docs/design-report.md) để biết phạm vi mô phỏng.
