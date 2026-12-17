"""Output đọc từ trace server và response HTTP thật; không giả lập kết quả."""

import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt

from .auth import issue_token
from .contract import validate_contract, validate_response
from .harness import ROOT, Service

SAMPLE_LINES = (
    "[HTTP GET /api/v1/orders/102] -> 200 OK | Payload + HATEOAS _links returned.",
    "[HTTP POST /api/v1/orders/102/pay] -> JWT Validated | State Updated to PAID.",
    "[HTTP DELETE /api/v1/orders/102] -> 409 Conflict | Cannot delete paid order.",
)
BODY = {
    "customer": "Trần Minh Khoa",
    "items": [{"name": "Sách", "quantity": 2, "unit_price": 150000}],
}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def run_demo(*, scenario="all", output: Path | None = None, quiet=False):
    if scenario not in {"all", "slide39"}:
        raise ValueError("Unknown demo scenario")
    stamp = datetime.now(timezone(timedelta(hours=7))).strftime("%Y%m%d-%H%M%S")
    output = (
        output or ROOT / "runs" / f"demo-{stamp}-{secrets.token_hex(3)}"
    ).resolve()
    output.mkdir(parents=True, exist_ok=False)
    emit = (lambda *_: None) if quiet else lambda line: print(line, flush=True)
    summary = {
        "passed": False,
        "scenario": scenario,
        "checks": [],
        "responses": [],
        "output_dir": str(output),
    }
    service = Service(output / "server")

    def call(method, path, expected, *, body=None, headers=None):
        response = service.client.request(method, path, json=body, headers=headers)
        check(
            response.status_code == expected,
            f"{method} {path}: expected {expected}, got {response.status_code}",
        )
        template = "/api/v1/orders"
        parts = path.removeprefix(template).strip("/").split("/")
        if path != template:
            template += "/{id}"
            if len(parts) == 2:
                template += "/" + parts[1]
        validate_response(response, template, method)
        event = service.event(response)
        check(event["status"] == expected, "Trace does not match HTTP status")
        summary["responses"].append({"event": event, "body": response.json()})
        return response.json(), event

    def follow(order, relation, expected=200):
        link = order["_links"][relation]
        return call(link["method"], link["href"], expected)

    try:
        with service:
            summary.update(server_pid=service.pid, server_port=service.port)
            emit(
                f"[LAB 11] RESTful Order Service | HTTP thật | server PID={service.pid}"
            )
            emit("[1] Trace mẫu giảng viên - slide 39")
            order, event = call("GET", "/api/v1/orders/102", 200)
            check(
                order["status"] == "CREATED"
                and {"pay", "cancel"} <= order["_links"].keys(),
                "Invalid seeded order",
            )
            check(event["console"] == SAMPLE_LINES[0], "GET trace differs from slide")
            emit(event["console"])
            paid, event = follow(order, "pay")
            check(paid["status"] == "PAID" and event["jwt_validated"], "Pay/JWT failed")
            check(
                set(paid["_links"]) == {"self", "collection", "ship"},
                "PAID links incorrect",
            )
            check(event["console"] == SAMPLE_LINES[1], "Pay trace differs from slide")
            emit(event["console"])
            _, event = call("DELETE", "/api/v1/orders/102", 409)
            check(
                event["console"] == SAMPLE_LINES[2], "Delete trace differs from slide"
            )
            emit(event["console"])
            after, _ = follow(paid, "self")
            check(after == paid, "Rejected delete changed the paid order")
            summary["checks"].append("slide39")
            emit("[CHECK] Đơn 102 vẫn PAID; chỉ còn link chuyển trạng thái ship.")

            if scenario == "all":
                emit("[2] CRUD và HATEOAS: client đi theo link server trả về")
                collection, _ = call("GET", "/api/v1/orders", 200)
                create = collection["_links"]["create"]
                created, _ = call(create["method"], create["href"], 201, body=BODY)
                replacement = {**BODY, "customer": "Nguyễn Thị Bình"}
                update = created["_links"]["update"]
                updated, _ = call(
                    update["method"], update["href"], 200, body=replacement
                )
                again, _ = call(update["method"], update["href"], 200, body=replacement)
                check(updated == again, "PUT is not idempotent")
                deleted, _ = follow(updated, "delete")
                check(deleted["deleted"], "DELETE failed")
                call("GET", updated["_links"]["self"]["href"], 404)
                emit(
                    "[CHECK] POST=201 + Location; PUT=200 (lặp lại giữ nguyên); DELETE=200; đọc lại=404."
                )
                cancelled, _ = call("POST", "/api/v1/orders", 201, body=BODY)
                cancelled, _ = follow(cancelled, "cancel")
                check(
                    cancelled["status"] == "CANCELLED"
                    and set(cancelled["_links"]) == {"self", "collection", "delete"},
                    "Cancel links incorrect",
                )
                follow(cancelled, "delete")
                shipped, _ = follow(paid, "ship")
                check(
                    shipped["status"] == "SHIPPED"
                    and set(shipped["_links"]) == {"self", "collection"},
                    "Ship links incorrect",
                )
                emit(
                    "[CHECK] Cancel -> CANCELLED (được xóa); Ship -> SHIPPED (chỉ xem)."
                )
                summary["checks"].append("crud_hateoas")
                emit("[3] Xử lý lỗi và bộ lọc JWT")
                call(
                    "POST", "/api/v1/orders", 400, body={"customer": "Lỗi", "items": []}
                )
                valid = issue_token(service.settings)
                payload = jwt.decode(valid, options={"verify_signature": False})
                payload["sub"] = "tampered"
                changed = jwt.encode(payload, secrets.token_hex(32), algorithm="HS256")
                for token in ("", changed, issue_token(service.settings, lifetime=-60)):
                    call(
                        "POST",
                        "/api/v1/orders/102/pay",
                        401,
                        headers={"Authorization": "Bearer " + token if token else ""},
                    )
                unchanged, _ = follow(shipped, "self")
                check(unchanged == shipped, "Unauthorized operation changed state")
                emit(
                    "[CHECK] Dữ liệu sai=400; JWT thiếu/sai chữ ký/hết hạn=401; dữ liệu không đổi."
                )
                summary["checks"].append("errors_jwt")

            validate_contract()
            remote = service.client.get("/openapi.json")
            check(
                remote.status_code == 200 and remote.json() == validate_contract(),
                "Runtime contract differs",
            )
            summary["checks"].append("openapi30")
            emit(
                "[CHECK] OpenAPI 3.0.3 YAML hợp lệ; contract khớp tài liệu HTTP đang phục vụ."
            )
        check(
            service.cleanup_verified and not service.forced_stop,
            "Server cleanup failed",
        )
        summary["passed"] = True
    except BaseException as exc:
        summary["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        summary["cleanup_verified"] = service.cleanup_verified
        summary["forced_stop"] = service.forced_stop
        (output / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        if not quiet:
            emit(
                f"[KẾT QUẢ] {'ĐẠT' if summary['passed'] else 'CHƯA ĐẠT'} | Đóng server/cổng TCP: {'OK' if service.cleanup_verified else 'LỖI'}"
            )
            emit(f"[LOG] {output / 'summary.json'}")
    return summary
