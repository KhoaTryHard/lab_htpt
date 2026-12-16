"""Vector ba thành phần, session và store có write log liên tục theo origin.

Không dùng thời gian vật lý để quyết định dữ liệu. Logical version do một proxy
cấp giúp mọi replica chọn cùng giá trị khi nhiều session ghi cùng key.
"""

import json
from dataclasses import asdict, dataclass, field
from typing import Any

REPLICAS = ("S1", "S2", "S3")
MODES = ("none", "mr", "ryw", "both")
Vector = tuple[int, int, int]
ZERO: Vector = (0, 0, 0)


def same_json(left: Any, right: Any) -> bool:
    """So sánh payload đúng kiểu JSON: true khác 1, không phụ thuộc thứ tự key."""
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(
        right, sort_keys=True, allow_nan=False
    )


def vector(value: Any) -> Vector:
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 3
        or any(type(x) is not int or x < 0 for x in value)
    ):
        raise ValueError("Vector needs exactly three nonnegative integers")
    return tuple(value)


def dominates(left: Vector, right: Vector) -> bool:
    return all(a >= b for a, b in zip(left, right, strict=True))


def merge(left: Vector, right: Vector) -> Vector:
    return tuple(max(a, b) for a, b in zip(left, right, strict=True))


def identifier(value: Any, name: str = "identifier") -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError(f"{name} must be a nonempty string of at most 256 characters")
    return value


@dataclass(frozen=True, eq=False)
class Write:
    origin: str
    sequence: int
    version: int
    session: str
    request_id: str
    key: str
    value: Any

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Write):
            return NotImplemented
        return same_json(self.to_dict(), other.to_dict())

    @property
    def dot(self) -> Vector:
        return tuple(self.sequence if n == self.origin else 0 for n in REPLICAS)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Write":
        if not isinstance(data, dict):
            raise ValueError("Write must be an object")
        if set(data) != set(cls.__dataclass_fields__):
            raise ValueError("Invalid write fields")
        item = cls(**data)
        if item.origin not in REPLICAS:
            raise ValueError("Unknown write origin")
        for name in ("sequence", "version"):
            if type(getattr(item, name)) is not int or getattr(item, name) <= 0:
                raise ValueError(f"{name} must be positive")
        for name in ("session", "request_id", "key"):
            identifier(getattr(item, name), name)
        return item


@dataclass
class Session:
    guarantees: str = "both"
    v_read: Vector = ZERO
    v_write: Vector = ZERO

    def required(self) -> Vector:
        result = self.v_read if self.guarantees in ("mr", "both") else ZERO
        return (
            merge(result, self.v_write)
            if self.guarantees in ("ryw", "both")
            else result
        )

    def to_dict(self) -> dict:
        return {
            "guarantees": self.guarantees,
            "V_read": list(self.v_read),
            "V_write": list(self.v_write),
        }


@dataclass
class Store:
    node: str
    clock: Vector = ZERO
    records: dict[str, Write] = field(default_factory=dict)
    log: dict[tuple[str, int], Write] = field(default_factory=dict)
    pending: dict[tuple[str, int], Write] = field(default_factory=dict)
    requests: dict[tuple[str, str], Write] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.node not in REPLICAS:
            raise ValueError("Unknown replica")

    def apply(self, writes: list[Write]) -> list[Write]:
        # Kiểm tra cả batch trước khi thay đổi store; phát hiện ID tái dùng.
        known = {**self.log, **self.pending}
        versions = {w.version: w for w in known.values()}
        request_ids = {(w.session, w.request_id): w for w in known.values()}
        for item in writes:
            dot = (item.origin, item.sequence)
            if dot in known and known[dot] != item:
                raise ValueError("Conflicting write ID")
            if item.version in versions and versions[item.version] != item:
                raise ValueError("Conflicting logical version")
            key = (item.session, item.request_id)
            if key in request_ids and request_ids[key] != item:
                raise ValueError("Conflicting request ID")
            known[dot] = versions[item.version] = request_ids[key] = item
        self.pending.update({k: w for k, w in known.items() if k not in self.log})
        applied = []
        for index, origin in enumerate(REPLICAS):
            while (origin, self.clock[index] + 1) in self.pending:
                dot = (origin, self.clock[index] + 1)
                item = self.pending.pop(dot)
                self.log[dot] = item
                self.requests[(item.session, item.request_id)] = item
                old = self.records.get(item.key)
                if old is None or item.version > old.version:
                    self.records[item.key] = item
                updated = list(self.clock)
                updated[index] += 1
                self.clock = tuple(updated)
                applied.append(item)
        return applied

    def write(
        self, *, version: int, session: str, request_id: str, key: str, value: Any
    ) -> Write:
        old = self.requests.get((session, request_id))
        if old:
            if not same_json((old.version, old.key, old.value), (version, key, value)):
                raise ValueError("Request ID reused with a different write")
            return old
        sequence = self.clock[REPLICAS.index(self.node)] + 1
        item = Write(self.node, sequence, version, session, request_id, key, value)
        self.apply([item])
        return item

    def missing_since(self, clock: Vector, limit: int) -> list[Write]:
        return sorted(
            (
                w
                for w in self.log.values()
                if w.sequence > clock[REPLICAS.index(w.origin)]
            ),
            key=lambda w: (REPLICAS.index(w.origin), w.sequence),
        )[:limit]

    def read(self, key: str, required: Vector) -> dict:
        # Không có await giữa kiểm tra clock và lấy record: snapshot cùng trạng thái.
        ready = dominates(self.clock, required)
        item = self.records.get(key) if ready else None
        return {
            "ready": ready,
            "vector": list(self.clock),
            "found": item is not None,
            "record": item.to_dict() if item else None,
        }
