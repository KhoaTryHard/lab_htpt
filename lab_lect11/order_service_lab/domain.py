"""Nghiệp vụ độc lập HTTP; khóa bảo vệ cả kiểm tra và cập nhật trạng thái."""

from copy import deepcopy
from threading import RLock
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]


class Item(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    name: Text
    quantity: int = Field(ge=1, le=1000)
    unit_price: int = Field(ge=1, le=1_000_000_000_000)


class OrderWrite(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    customer: Text
    items: list[Item] = Field(min_length=1, max_length=100)


class OrderError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def representation(order):
    result = deepcopy(order)
    path = f"/api/v1/orders/{order['id']}"
    links = {
        "self": {"href": path, "method": "GET"},
        "collection": {"href": "/api/v1/orders", "method": "GET"},
    }
    if order["status"] == "CREATED":
        links.update(
            update={"href": path, "method": "PUT"},
            delete={"href": path, "method": "DELETE"},
            pay={"href": path + "/pay", "method": "POST"},
            cancel={"href": path + "/cancel", "method": "POST"},
        )
    elif order["status"] == "PAID":
        links["ship"] = {"href": path + "/ship", "method": "POST"}
    elif order["status"] == "CANCELLED":
        links["delete"] = {"href": path, "method": "DELETE"}
    result["_links"] = links
    return result


class OrderStore:
    def __init__(self, *, seed_demo=False):
        self._lock = RLock()
        self._orders = {}
        self._next_id = 103 if seed_demo else 1
        if seed_demo:
            self._orders[102] = self._record(
                102,
                OrderWrite(
                    customer="Nguyễn Văn An",
                    items=[
                        Item(
                            name="Giáo trình Hệ thống phân tán",
                            quantity=1,
                            unit_price=200000,
                        )
                    ],
                ),
            )

    @staticmethod
    def _record(order_id, body):
        return {
            "id": order_id,
            **body.model_dump(),
            "total": sum(item.quantity * item.unit_price for item in body.items),
            "status": "CREATED",
        }

    def _find(self, order_id):
        if order_id not in self._orders:
            raise OrderError(404, "ORDER_NOT_FOUND", "Order not found.")
        return self._orders[order_id]

    def list(self):
        with self._lock:
            return [representation(self._orders[key]) for key in sorted(self._orders)]

    def get(self, order_id):
        with self._lock:
            return representation(self._find(order_id))

    def create(self, body):
        with self._lock:
            order_id = self._next_id
            self._next_id += 1
            self._orders[order_id] = self._record(order_id, body)
            return representation(self._orders[order_id])

    def replace(self, order_id, body):
        with self._lock:
            if self._find(order_id)["status"] != "CREATED":
                raise OrderError(
                    409, "STATE_CONFLICT", "Only created orders can be updated."
                )
            self._orders[order_id] = self._record(order_id, body)
            return representation(self._orders[order_id])

    def delete(self, order_id):
        with self._lock:
            status = self._find(order_id)["status"]
            if status not in {"CREATED", "CANCELLED"}:
                message = (
                    "Cannot delete paid order."
                    if status == "PAID"
                    else "Cannot delete shipped order."
                )
                raise OrderError(409, "STATE_CONFLICT", message)
            del self._orders[order_id]
            return {"id": order_id, "deleted": True}

    def transition(self, order_id, action):
        transitions = {
            "pay": ("CREATED", "PAID"),
            "cancel": ("CREATED", "CANCELLED"),
            "ship": ("PAID", "SHIPPED"),
        }
        source, target = transitions[action]
        with self._lock:
            order = self._find(order_id)
            if order["status"] != source:
                raise OrderError(
                    409,
                    "STATE_CONFLICT",
                    f"Cannot {action} order in state {order['status']}.",
                )
            order["status"] = target
            return representation(order)
