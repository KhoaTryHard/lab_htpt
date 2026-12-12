"""Mo form dang ky qua proxy va giu dich vu cho den khi nhan Ctrl+C."""

import argparse
import logging
import signal
import sys
import time

from latency_lab.demo import interrupted
from latency_lab.processes import LabServices


def parse_options(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lab 01: form đăng ký và so sánh A/B trên web")
    parser.add_argument("--server-port", type=int, default=3001, help="Cổng server (mặc định 3001)")
    parser.add_argument("--proxy-port", type=int, default=3000, help="Cổng proxy (mặc định 3000)")
    return parser.parse_args(argv)


def run(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), interrupted)
    try:
        options = parse_options(argv)
        with LabServices(
            server_port=options.server_port, proxy_port=options.proxy_port
        ) as services:
            logging.info("LAB 01 - REGISTRATION FORM")
            logging.info("Mở form đăng ký: http://127.0.0.1:%s/", options.proxy_port)
            logging.info(
                "A/server: lỗi sau round-trip; B/client: kiểm tra định dạng tại trình duyệt."
            )
            logging.info("Ctrl+C để dừng server/proxy. Dừng web trước khi chạy benchmark.")
            while True:
                services.check_running()
                time.sleep(0.2)
    except KeyboardInterrupt:
        logging.info("\nĐã dừng form web và các tiến trình server/proxy.")
        return 130
    except (OSError, ValueError, RuntimeError) as error:
        logging.error("Không thể chạy form web: %s", error)
        return 1


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
