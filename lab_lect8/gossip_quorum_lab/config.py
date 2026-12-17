"""Cấu hình một phiên: membership và chính sách quorum cố định."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .model import NODES, integer, quorum


@dataclass(frozen=True)
class Config:
    addresses: dict[str, tuple[str, int]]
    output: Path
    nr: int = 3
    nw: int = 3
    gossip: bool = True
    gossip_interval: float = 2.0
    peer_timeout: float = 0.6
    operation_timeout: float = 2.0
    batch_size: int = 16

    @classmethod
    def load(cls, path: Path) -> "Config":
        path = Path(path).resolve()
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("config must be an object")
        allowed = set(cls.__dataclass_fields__)
        if set(data) - allowed:
            raise ValueError(f"unknown config fields: {set(data) - allowed}")
        raw = data.get("addresses")
        if not isinstance(raw, dict) or set(raw) != set(NODES):
            raise ValueError("addresses must contain PROXY and S1..S5")
        addresses = {}
        for node, address in raw.items():
            if not isinstance(address, dict) or set(address) != {"host", "port"}:
                raise ValueError("invalid address")
            if address["host"] != "127.0.0.1":
                raise ValueError("lab endpoints must use 127.0.0.1")
            addresses[node] = (
                address["host"],
                integer(address["port"], 1, 65535, "port"),
            )
        if len(set(addresses.values())) != 6:
            raise ValueError("six distinct endpoints required")
        data["addresses"] = addresses
        data["output"] = (
            path.parent / data.get("output", "runs/manual/trace")
        ).resolve()
        result = cls(**data)
        quorum(result.nr, result.nw)
        if type(result.gossip) is not bool:
            raise ValueError("gossip must be boolean")
        integer(result.batch_size, 1, 32, "batch_size")
        for name in ("gossip_interval", "peer_timeout", "operation_timeout"):
            value = getattr(result, name)
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or not 0 < value <= 60
            ):
                raise ValueError(f"{name} must be finite and in (0, 60]")
        if result.peer_timeout >= result.operation_timeout:
            raise ValueError("peer_timeout must be less than operation_timeout")
        return result
