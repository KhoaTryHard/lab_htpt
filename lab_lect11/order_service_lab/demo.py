"""Điều phối demo HTTP; từng kịch bản chỉ in kết quả đã được kiểm chứng."""

import json
import secrets
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt

from .auth import issue_token
from .contract import template_for_path, validate_contract, validate_response, yaml_text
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


@dataclass(frozen=True)
class Exchange:
    body: dict
    event: dict
    headers: dict


class DemoClient:
    def __init__(self, service, responses):
        self.service = service
        self.responses = responses

    def call(self, method, path, expected, *, body=None, headers=None):
        response = self.service.client.request(method, path, json=body, headers=headers)
        check(
            response.status_code == expected,
            f"{method} {path}: expected {expected}, got {response.status_code}",
        )
        validate_response(response, template_for_path(path, method), method)
        event = self.service.event(response)
        check(event["status"] == expected, "Trace does not match HTTP status")
        result = Exchange(response.json(), event, dict(response.headers))
        self.responses.append(asdict(result))
        return result

    def follow(self, order, relation, expected=200, **kwargs):
        link = order["_links"][relation]
        return self.call(link["method"], link["href"], expected, **kwargs)


def slide39(client, presentation):
    presentation.line("[1] Mẫu slide 39 và HATEOAS")
    original = client.call("GET", "/api/v1/orders/102", 200)
    check(
        original.body["status"] == "CREATED"
        and {"pay", "cancel"} <= original.body["_links"].keys(),
        "Invalid seeded order",
    )
    check(original.event["console"] == SAMPLE_LINES[0], "GET trace differs from slide")
    presentation.line(original.event["console"])
    paid = client.follow(original.body, "pay")
    check(
        paid.body["status"] == "PAID" and paid.event["jwt_validated"], "Pay/JWT failed"
    )
    check(
        set(paid.body["_links"]) == {"self", "collection", "ship"},
        "PAID links incorrect",
    )
    check(paid.event["console"] == SAMPLE_LINES[1], "Pay trace differs from slide")
    presentation.line(paid.event["console"])
    rejected = client.call("DELETE", "/api/v1/orders/102", 409)
    check(
        rejected.event["console"] == SAMPLE_LINES[2], "Delete trace differs from slide"
    )
    presentation.line(rejected.event["console"])
    after = client.follow(paid.body, "self")
    check(after.body == paid.body, "Rejected delete changed the paid order")
    presentation.links(original.body, "Trước Pay")
    presentation.links(paid.body, "Sau Pay")
    presentation.line(
        f"[CHECK] Sau DELETE 409: đơn {after.body['id']} vẫn {after.body['status']}; dữ liệu không đổi."
    )
    return paid.body


def crud_and_transitions(client, presentation, paid):
    presentation.line("[2] CRUD và chuyển trạng thái")
    collection = client.call("GET", "/api/v1/orders", 200)
    created = client.follow(collection.body, "create", 201, body=BODY)
    location = created.headers["location"]
    check(
        location == created.body["_links"]["self"]["href"],
        "Location differs from resource URI",
    )
    presentation.http(created.event, f"id={created.body['id']}; Location={location}")
    replacement = {**BODY, "customer": "Nguyễn Thị Bình"}
    updated = client.follow(created.body, "update", body=replacement)
    check(
        updated.body["customer"] == replacement["customer"],
        "PUT did not replace customer",
    )
    presentation.http(updated.event, f"customer={updated.body['customer']}.")
    repeated = client.follow(updated.body, "update", body=replacement)
    check(updated.body == repeated.body, "PUT is not idempotent")
    deleted = client.follow(updated.body, "delete")
    check(deleted.body["deleted"], "DELETE failed")
    presentation.http(deleted.event, f"deleted={json.dumps(deleted.body['deleted'])}.")
    missing = client.follow(updated.body, "self", 404)
    presentation.http(missing.event, missing.body["error"]["message"])
    cancellable = client.follow(collection.body, "create", 201, body=BODY)
    cancelled = client.follow(cancellable.body, "cancel")
    check(
        cancelled.body["status"] == "CANCELLED"
        and set(cancelled.body["_links"]) == {"self", "collection", "delete"},
        "Cancel links incorrect",
    )
    presentation.transition(cancellable.body, cancelled.body, cancelled.event)
    client.follow(cancelled.body, "delete")
    shipped = client.follow(paid, "ship")
    check(
        shipped.body["status"] == "SHIPPED"
        and set(shipped.body["_links"]) == {"self", "collection"},
        "Ship links incorrect",
    )
    presentation.transition(paid, shipped.body, shipped.event)
    return shipped.body


def errors_and_jwt(client, presentation, current):
    presentation.line("[3] Lỗi, JWT và OpenAPI 3.0")
    invalid = client.call(
        "POST", "/api/v1/orders", 400, body={"customer": "Lỗi", "items": []}
    )
    presentation.http(invalid.event, invalid.body["error"]["message"])
    settings = client.service.settings
    payload = jwt.decode(issue_token(settings), options={"verify_signature": False})
    payload["sub"] = "tampered"
    changed = jwt.encode(payload, secrets.token_hex(32), algorithm="HS256")
    attempts = []
    for label, token in (
        ("thiếu", ""),
        ("sai chữ ký", changed),
        ("hết hạn", issue_token(settings, lifetime=-60)),
    ):
        rejected = client.call(
            "POST",
            "/api/v1/orders/102/pay",
            401,
            headers={"Authorization": "Bearer " + token if token else ""},
        )
        check(not rejected.event["jwt_validated"], "Invalid JWT was accepted")
        attempts.append((label, rejected.event))
    after = client.follow(current, "self")
    check(after.body == current, "Unauthorized operation changed state")
    presentation.jwt_errors(attempts)


def openapi_contract(client, presentation):
    contract = validate_contract()
    remote = client.service.client.get("/openapi.json")
    check(
        remote.status_code == 200 and remote.json() == contract,
        "Runtime contract differs",
    )
    path = ROOT / "openapi.yaml"
    if not path.is_file():
        path = Path(__file__).with_name("openapi.yaml")
    check(
        path.read_text(encoding="utf-8") == yaml_text(),
        "Exported YAML differs from runtime contract",
    )
    presentation.contract(contract["openapi"], path)
    return {"version": contract["openapi"], "file": str(path)}


def run_demo(*, scenario="all", output: Path | None = None, quiet=False):
    if scenario not in {"all", "slide39"}:
        raise ValueError("Unknown demo scenario")
    stamp = datetime.now(timezone(timedelta(hours=7))).strftime("%Y%m%d-%H%M%S")
    output = (
        output or ROOT / "runs" / f"demo-{stamp}-{secrets.token_hex(3)}"
    ).resolve()
    output.mkdir(parents=True, exist_ok=False)
    presentation = Presentation(quiet=quiet)
    summary = {
        "passed": False,
        "scenario": scenario,
        "checks": [],
        "responses": [],
        "output_dir": str(output),
    }
    service = Service(output / "server")
    client = DemoClient(service, summary["responses"])
    try:
        with service:
            summary.update(server_pid=service.pid, server_port=service.port)
            presentation.line("[LAB 11] RESTful Order Management Service")
            paid = slide39(client, presentation)
            summary["checks"].append("slide39")
            if scenario == "all":
                shipped = crud_and_transitions(client, presentation, paid)
                summary["checks"].append("crud_hateoas")
                errors_and_jwt(client, presentation, shipped)
                summary["checks"].append("errors_jwt")
            summary["openapi"] = openapi_contract(client, presentation)
            summary["checks"].append("openapi30")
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
