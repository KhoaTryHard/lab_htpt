"""Output đọc từ trace server và response HTTP thật; không giả lập kết quả."""

import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt

from .auth import issue_token
from .contract import validate_contract, validate_response, yaml_text
from .harness import ROOT, Service
from .presentation import Presentation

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
    presentation = Presentation(quiet=quiet)
    emit = presentation.line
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
        summary["responses"].append(
            {"event": event, "body": response.json(), "headers": dict(response.headers)}
        )
        return response.json(), event

    def follow(order, relation, expected=200):
        link = order["_links"][relation]
        return call(link["method"], link["href"], expected)

    try:
        with service:
            summary.update(server_pid=service.pid, server_port=service.port)
            emit("[LAB 11] RESTful Order Management Service")
            emit("[1] Mẫu slide 39 và HATEOAS")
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
            presentation.links(order, "Trước Pay")
            presentation.links(paid, "Sau Pay")
            emit(
                f"[CHECK] Sau DELETE 409: đơn {after['id']} vẫn {after['status']}; dữ liệu không đổi."
            )

            if scenario == "all":
                emit("[2] CRUD và chuyển trạng thái")
                collection, _ = call("GET", "/api/v1/orders", 200)
                create = collection["_links"]["create"]
                created, event = call(create["method"], create["href"], 201, body=BODY)
                location = summary["responses"][-1]["headers"]["location"]
                check(
                    location == created["_links"]["self"]["href"],
                    "Location differs from resource URI",
                )
                presentation.http(event, f"id={created['id']}; Location={location}")
                replacement = {**BODY, "customer": "Nguyễn Thị Bình"}
                update = created["_links"]["update"]
                updated, event = call(
                    update["method"], update["href"], 200, body=replacement
                )
                check(
                    updated["customer"] == replacement["customer"],
                    "PUT did not replace customer",
                )
                presentation.http(event, f"customer={updated['customer']}.")
                again, _ = call(update["method"], update["href"], 200, body=replacement)
                check(updated == again, "PUT is not idempotent")
                deleted, event = follow(updated, "delete")
                check(deleted["deleted"], "DELETE failed")
                presentation.http(event, f"deleted={json.dumps(deleted['deleted'])}.")
                missing, event = call("GET", updated["_links"]["self"]["href"], 404)
                presentation.http(event, missing["error"]["message"])
                cancellable, _ = call("POST", "/api/v1/orders", 201, body=BODY)
                cancelled, event = follow(cancellable, "cancel")
                check(
                    cancelled["status"] == "CANCELLED"
                    and set(cancelled["_links"]) == {"self", "collection", "delete"},
                    "Cancel links incorrect",
                )
                presentation.transition(cancellable, cancelled, event)
                follow(cancelled, "delete")
                shipped, event = follow(paid, "ship")
                check(
                    shipped["status"] == "SHIPPED"
                    and set(shipped["_links"]) == {"self", "collection"},
                    "Ship links incorrect",
                )
                presentation.transition(paid, shipped, event)
                summary["checks"].append("crud_hateoas")
                emit("[3] Lỗi, JWT và OpenAPI 3.0")
                invalid, event = call(
                    "POST", "/api/v1/orders", 400, body={"customer": "Lỗi", "items": []}
                )
                presentation.http(event, invalid["error"]["message"])
                valid = issue_token(service.settings)
                payload = jwt.decode(valid, options={"verify_signature": False})
                payload["sub"] = "tampered"
                changed = jwt.encode(payload, secrets.token_hex(32), algorithm="HS256")
                attempts = []
                for label, token in (
                    ("thiếu", ""),
                    ("sai chữ ký", changed),
                    ("hết hạn", issue_token(service.settings, lifetime=-60)),
                ):
                    _, event = call(
                        "POST",
                        "/api/v1/orders/102/pay",
                        401,
                        headers={"Authorization": "Bearer " + token if token else ""},
                    )
                    check(not event["jwt_validated"], "Invalid JWT was accepted")
                    attempts.append((label, event))
                unchanged, _ = follow(shipped, "self")
                check(unchanged == shipped, "Unauthorized operation changed state")
                presentation.jwt_errors(attempts)
                summary["checks"].append("errors_jwt")

            contract = validate_contract()
            remote = service.client.get("/openapi.json")
            check(
                remote.status_code == 200 and remote.json() == contract,
                "Runtime contract differs",
            )
            contract_path = ROOT / "openapi.yaml"
            if not contract_path.is_file():
                # Wheel đã cài dùng chính YAML được đóng gói cùng package.
                contract_path = Path(__file__).with_name("openapi.yaml")
            check(
                contract_path.read_text(encoding="utf-8") == yaml_text(),
                "Exported YAML differs from runtime contract",
            )
            summary["openapi"] = {
                "version": contract["openapi"],
                "file": str(contract_path),
            }
            summary["checks"].append("openapi30")
            presentation.contract(contract["openapi"], contract_path)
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
        presentation.finish(summary, output / "summary.json")
    return summary
