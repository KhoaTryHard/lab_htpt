"""Nhãn trình bày và UTF-8; nonce đầy đủ vẫn được dùng trong giao thức/trace."""

import sys

SCENARIO_TITLES = {
    "slide40": "Xác thực KDC và Secure RPC (slide 40)",
    "integrity": "Toàn vẹn: từ chối gói bị sửa",
    "replay": "Chống phát lại: nonce chỉ dùng một lần",
    "authentication": "Kiểm tra đáp án challenge sai",
    "confidentiality": "Kiểm tra bí mật dữ liệu và IV mới",
    "expiry": "Kiểm tra ticket hết hạn",
    "network": "Kiểm tra frame lỗi và phục hồi kết nối",
}


def short_nonce(value: str | int) -> str:
    text = str(value)
    return f"{text[:8]}…{text[-4:]}" if len(text) > 12 else text


def configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
