"""HTTP adapter; lỗi nhập liệu trả 400 theo slide thay cho FastAPI 422."""

import uuid
from typing import Annotated

from fastapi import APIRouter, FastAPI, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException

from .auth import authenticate
from .config import Settings
from .contract import load_contract, yaml_text
from .domain import OrderError, OrderStore, OrderWrite
from .trace import Trace

OrderId = Annotated[int, Path(ge=1)]


def error_response(request, status, code, message, headers=None):
    request.state.trace_message = message
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers=headers,
    )


def create_app(settings: Settings | None = None, *, seed_demo=False, trace_path=None):
    app = FastAPI(title="RESTful Order Management Service", version="1.0.0")
    app.state.settings = settings or Settings.fresh()
    app.state.store = store = OrderStore(seed_demo=seed_demo)
    trace = Trace(trace_path)
    app.openapi = load_contract
    app.openapi_version = "3.0.3"

    @app.middleware("http")
    async def record_request(request, call_next):
        request_id = uuid.uuid4().hex
        protected = request.url.path == "/api/v1/orders" or request.url.path.startswith(
            "/api/v1/orders/"
        )
        if protected:
            try:
                authenticate(request)
            except HTTPException as exc:
                response = error_response(
                    request, 401, "UNAUTHORIZED", str(exc.detail), exc.headers
                )
            else:
                response = await call_next(request)
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["Cache-Control"] = "no-store"
        if request.url.path.startswith("/api/v1/orders"):
            trace.record(
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                request_id=request_id,
                authenticated=getattr(request.state, "jwt_validated", False),
                message=getattr(request.state, "trace_message", "Request completed."),
            )
        return response

    @app.exception_handler(OrderError)
    async def domain_error(request, exc):
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        return error_response(request, 400, "BAD_REQUEST", "Invalid request data.")

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        code = "UNAUTHORIZED" if exc.status_code == 401 else "HTTP_ERROR"
        return error_response(
            request, exc.status_code, code, str(exc.detail), exc.headers
        )

    @app.get("/health", include_in_schema=False)
    def health():
        return {"ready": True}

    @app.get("/openapi.yaml", include_in_schema=False)
    def openapi_yaml():
        return Response(yaml_text(), media_type="application/yaml")

    router = APIRouter(prefix="/api/v1/orders")

    @router.get("")
    def list_orders(request: Request):
        request.state.trace_message = "Order collection + HATEOAS _links returned."
        return {
            "orders": store.list(),
            "_links": {
                "self": {"href": "/api/v1/orders", "method": "GET"},
                "create": {"href": "/api/v1/orders", "method": "POST"},
            },
        }

    @router.post("", status_code=201)
    def create_order(body: OrderWrite, request: Request):
        order = store.create(body)
        request.state.trace_message = "Order created in CREATED state."
        return JSONResponse(
            order,
            status_code=201,
            headers={"Location": order["_links"]["self"]["href"]},
        )

    @router.get("/{id}")
    def get_order(id: OrderId, request: Request):
        order = store.get(id)
        request.state.trace_message = "Payload + HATEOAS _links returned."
        return order

    @router.put("/{id}")
    def replace_order(id: OrderId, body: OrderWrite, request: Request):
        order = store.replace(id, body)
        request.state.trace_message = "Order fully replaced."
        return order

    @router.delete("/{id}")
    def delete_order(id: OrderId, request: Request):
        result = store.delete(id)
        request.state.trace_message = "Order deleted."
        return result

    def action_endpoint(action):
        def endpoint(id: OrderId, request: Request):
            order = store.transition(id, action)
            request.state.trace_message = f"State Updated to {order['status']}."
            return order

        return endpoint

    for action in ("pay", "cancel", "ship"):
        router.add_api_route(
            "/{id}/" + action,
            action_endpoint(action),
            methods=["POST"],
            name=action + "Order",
        )
    app.include_router(router)
    return app
