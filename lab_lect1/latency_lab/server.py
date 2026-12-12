"""Server dang ky va phan phoi module JavaScript validation cho client."""

import json
import os
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException

from latency_lab import ROOT
from latency_lab.store import RegistrationStore
from latency_lab.validation import validate_registration

MAX_BODY_BYTES = 16 * 1024


def create_app(
    *, store: RegistrationStore | None = None, allow_test_reset: bool = False
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    registrations = store if store is not None else RegistrationStore()

    @app.get("/")
    async def registration_form() -> FileResponse:
        return FileResponse(ROOT / "web" / "index.html", media_type="text/html")

    @app.get("/app.js")
    async def browser_client() -> FileResponse:
        return FileResponse(ROOT / "web" / "app.js", media_type="text/javascript")

    @app.get("/styles.css")
    async def browser_styles() -> FileResponse:
        return FileResponse(ROOT / "web" / "styles.css", media_type="text/css")

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, error: HTTPException) -> JSONResponse:
        code = "NOT_FOUND" if error.status_code == 404 else "HTTP_ERROR"
        return JSONResponse({"ok": False, "code": code}, status_code=error.status_code)

    @app.get("/api/health")
    async def health() -> dict:
        return {"ok": True, "registrations": registrations.size()}

    @app.post("/api/register")
    async def register(request: Request) -> JSONResponse:
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > MAX_BODY_BYTES:
                return JSONResponse({"ok": False, "code": "BODY_TOO_LARGE"}, status_code=413)
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return JSONResponse({"ok": False, "code": "INVALID_JSON"}, status_code=400)

        checked = validate_registration(payload)
        if not checked["valid"]:
            return JSONResponse(
                {"ok": False, "code": "VALIDATION_ERROR", "errors": checked["errors"]},
                status_code=422,
            )
        value = checked["value"]
        # Check-then-insert khong co await de tranh xen ke request trong mot worker.
        if registrations.has(value["email"]):
            return JSONResponse(
                {
                    "ok": False,
                    "code": "EMAIL_EXISTS",
                    "errors": {"email": "Email này đã được đăng ký."},
                },
                status_code=409,
            )
        record = {"id": str(uuid4()), "fullName": value["fullName"], "email": value["email"]}
        registrations.add(record)
        return JSONResponse(
            {"ok": True, "registrationId": record["id"], "message": "Đăng ký thành công."},
            status_code=201,
        )

    if allow_test_reset:

        @app.post("/api/test/reset")
        async def reset() -> dict:
            registrations.reset()
            return {"ok": True}

    @app.get("/shared/validation.mjs")
    async def validation_module() -> FileResponse:
        return FileResponse(ROOT / "shared" / "validation.mjs", media_type="text/javascript")

    return app


def main() -> None:
    uvicorn.run(
        create_app(allow_test_reset=os.environ.get("ALLOW_TEST_RESET") == "1"),
        host="127.0.0.1",
        port=int(os.environ.get("SERVER_PORT", "3001")),
        workers=1,
        access_log=False,
    )


if __name__ == "__main__":
    main()
