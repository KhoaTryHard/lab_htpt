"""Đọc cấu hình chung; đường dẫn trace tương đối theo vị trí file config."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .model import REPLICAS

NODES = ("PROXY", *REPLICAS)


@dataclass(frozen=True)
class Config:
    addresses: dict[str, tuple[str, int]]
    output: Path
    replication: bool = True
    replication_delay: float = 0.3
    operation_timeout: float = 2.0
    peer_timeout: float = 0.25
    sync_interval: float = 0.05
    batch_size: int = 64

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        path = Path(path).resolve()
        data = json.loads(path.read_text(encoding="utf-8"))
        raw = data.get("addresses", {})
        if set(raw) != set(NODES):
            raise ValueError("addresses must contain exactly PROXY, S1, S2, S3")
        addresses = {}
        for name, item in raw.items():
            host, port = item["host"], item["port"]
            if (
                not isinstance(host, str)
                or not host
                or type(port) is not int
                or not 0 < port < 65536
            ):
                raise ValueError(f"Invalid address for {name}")
            addresses[name] = (host, port)
        if len(set(addresses.values())) != 4:
            raise ValueError("Each node must have a distinct address")
        options = {}
        for name, default in (
            ("replication_delay", 0.3),
            ("operation_timeout", 2.0),
            ("peer_timeout", 0.25),
            ("sync_interval", 0.05),
        ):
            value = data.get(name, default)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError(f"Invalid {name}")
            if name != "replication_delay" and value == 0:
                raise ValueError(f"{name} must be positive")
            options[name] = float(value)
        replication = data.get("replication", True)
        batch_size = data.get("batch_size", 64)
        if (
            type(replication) is not bool
            or type(batch_size) is not int
            or not 1 <= batch_size <= 1000
        ):
            raise ValueError("Invalid replication or batch_size")
        return cls(
            addresses,
            path.parent / data.get("output", "trace"),
            replication,
            batch_size=batch_size,
            **options,
        )
