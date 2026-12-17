"""Định dạng trình bày từ response/trace đã kiểm tra của demo HTTP."""

from http import HTTPStatus
from pathlib import Path


def display_path(path: Path):
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


class Presentation:
    def __init__(self, *, quiet=False):
        self.quiet = quiet

    def line(self, text):
        if not self.quiet:
            print(text, flush=True)

    def links(self, order, label):
        for relation in ("pay", "cancel", "ship"):
            if relation in order["_links"]:
                link = order["_links"][relation]
                self.line(
                    f"[HATEOAS] {label} ({order['status']}): {relation} "
                    f"{{method={link['method']}, href={link['href']}}}"
                )

    def http(self, event, detail):
        self.line(
            f"[HTTP {event['method']} {event['path']}] -> "
            f"{event['status']} {HTTPStatus(event['status']).phrase} | {detail}"
        )

    def transition(self, before, after, event):
        self.http(
            event,
            f"{before['status']} -> {after['status']}; "
            f"_links={', '.join(after['_links'])}.",
        )

    def jwt_errors(self, attempts):
        result = ", ".join(f"{label}={event['status']}" for label, event in attempts)
        self.line(f"[JWT] {result} (Unauthorized); dữ liệu không đổi.")

    def contract(self, version, path):
        self.line(f"[OPENAPI] {version} YAML hợp lệ | File nộp: {display_path(path)}")

    def finish(self, summary, path):
        self.line(
            f"[KẾT QUẢ] {'ĐẠT' if summary['passed'] else 'CHƯA ĐẠT'} | "
            f"Đóng server/cổng TCP: {'OK' if summary['cleanup_verified'] else 'LỖI'}"
        )
        self.line(f"[LOG] {display_path(path)}")
