"""Kiểm tra quorum và quy tắc hợp nhất; không phụ thuộc giao tiếp mạng."""

from dataclasses import asdict, dataclass

REPLICAS = ("S1", "S2", "S3", "S4", "S5")
NODES = ("PROXY", *REPLICAS)


def integer(value: object, minimum: int, maximum: int, name: str) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}]")
    return value


def quorum(nr: object, nw: object) -> tuple[int, int]:
    r = integer(nr, 1, 5, "NR")
    w = integer(nw, 1, 5, "NW")
    if r + w <= 5 or 2 * w <= 5:
        raise ValueError("Gifford requires NR+NW>5 and 2*NW>5")
    return r, w


def key_text(key: object) -> str:
    if not isinstance(key, str) or not 1 <= len(key.encode("utf-8")) <= 256:
        raise ValueError("key must contain 1..256 UTF-8 bytes")
    return key


@dataclass(frozen=True)
class Record:
    value: str | None
    version_number: int
    is_tombstone: bool

    def __post_init__(self) -> None:
        integer(self.version_number, 1, 2**63 - 1, "version_number")
        if type(self.is_tombstone) is not bool:
            raise ValueError("is_tombstone must be boolean")
        if self.is_tombstone:
            if self.value is not None:
                raise ValueError("tombstone value must be null")
        elif not isinstance(self.value, str) or len(self.value.encode("utf-8")) > 4096:
            raise ValueError("value must be a string of at most 4096 UTF-8 bytes")

    def wire(self) -> dict:
        return asdict(self)

    @classmethod
    def parse(cls, data: object) -> "Record":
        if not isinstance(data, dict) or set(data) != {
            "value",
            "version_number",
            "is_tombstone",
        }:
            raise ValueError("invalid record fields")
        return cls(**data)


def newest(local: Record | None, incoming: Record) -> Record:
    if local is None or incoming.version_number > local.version_number:
        return incoming
    if incoming.version_number == local.version_number and incoming != local:
        raise ValueError("VERSION_CONFLICT: equal version with different content")
    return local
