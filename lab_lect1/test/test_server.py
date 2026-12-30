"""Kiem tra API dang ky va module JavaScript phan phoi cho may khach."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from latency_lab.server import MAX_BODY_BYTES, create_app


def test_registration_and_normalized_duplicate(client, valid) -> None:
    assert client.get("/api/health").json() == {"ok": True, "registrations": 1}
    result = client.post("/api/register", json=valid)
    assert result.status_code == 201
    assert result.json()["ok"] is True
    assert result.json()["message"] == "Đăng ký thành công."
    assert UUID(result.json()["registrationId"]).version == 4
    duplicate = client.post("/api/register", json={**valid, "email": "  A@EXAMPLE.TEST  "})
    assert duplicate.status_code == 409
    assert duplicate.json() == {
        "ok": False,
        "code": "EMAIL_EXISTS",
        "errors": {"email": "Email này đã được đăng ký."},
    }
    assert client.get("/api/health").json()["registrations"] == 2


def test_server_independently_rejects_bad_input(client, valid) -> None:
    result = client.post("/api/register", json={**valid, "email": "broken"})
    assert result.status_code == 422
    assert result.json() == {
        "ok": False,
        "code": "VALIDATION_ERROR",
        "errors": {"email": "Email không đúng định dạng."},
    }
    assert client.get("/api/health").json()["registrations"] == 1


def test_reset_is_opt_in(client, valid) -> None:
    client.post("/api/register", json=valid)
    assert client.post("/api/test/reset").json() == {"ok": True}
    assert client.get("/api/health").json()["registrations"] == 1
    with TestClient(create_app()) as production:
        assert production.post("/api/test/reset").status_code == 404


def test_module_and_missing_routes(client) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'lang="vi"' in page.text
    assert '<form id="registration" novalidate' in page.text
    assert 'name="confirmPassword"' in page.text
    assert 'value="server" checked' in page.text
    assert 'value="1000" selected' in page.text
    for route, mime in (("/app.js", "javascript"), ("/styles.css", "text/css")):
        asset = client.get(route)
        assert asset.status_code == 200
        assert mime in asset.headers["content-type"]
    module = client.get("/shared/validation.mjs")
    assert module.status_code == 200
    assert "javascript" in module.headers["content-type"]
    assert "export function validateRegistration" in module.text
    assert client.get("/api/missing").json() == {"ok": False, "code": "NOT_FOUND"}
    assert client.get("/missing.txt").status_code == 404


def test_bad_json_and_body_limit(client) -> None:
    assert client.post("/api/register", content=b"{").status_code == 400
    assert client.post("/api/register", content=b"x" * (MAX_BODY_BYTES + 1)).status_code == 413
    null_result = client.post("/api/register", content=b"null")
    assert null_result.status_code == 422
    assert len(null_result.json()["errors"]) == 4


@pytest.mark.parametrize("method,path", [("GET", "/api/register"), ("PUT", "/api/health")])
def test_known_endpoint_rejects_wrong_method(client, method, path) -> None:
    result = client.request(method, path)
    assert result.status_code == 405
    assert result.json() == {"ok": False, "code": "HTTP_ERROR"}


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "OPTIONS"])
def test_unknown_endpoint_returns_not_found(client, method) -> None:
    result = client.request(method, "/api/missing")
    assert result.status_code == 404
    assert result.json() == {"ok": False, "code": "NOT_FOUND"}


def test_forged_validation_flag_cannot_skip_server_checks(client, valid) -> None:
    body = {**valid, "confirmPassword": "wrong-confirmation", "valid": True}
    before = client.get("/api/health").json()
    response = client.post("/api/register", json=body)
    assert response.status_code == 422
    assert "confirmPassword" in response.json()["errors"]
    assert valid["password"] not in response.text
    assert client.get("/api/health").json() == before
