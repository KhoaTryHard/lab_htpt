"""Sinh cau hinh theo vai tro; cac khoa chi nam trong thu muc runtime."""

import json
import math
import secrets
import socket
from dataclasses import dataclass
from pathlib import Path

from .crypto import b64, unb64


@dataclass
class Config:
    role: str
    addresses: dict[str, tuple[str, int]]
    keys: dict[str, bytes]
    output: Path
    ticket_ttl: float = 120.0
    clock_skew: float = 5.0
    timeout: float = 2.0

    @classmethod
    def load(cls, path: Path, role: str | None = None):
        path = Path(path).resolve()
        data = json.loads(path.read_text(encoding="utf-8"))
        actual = data["role"]
        expected_keys = {"KDC": {"Alice", "Bob"}, "Bob": {"Bob"}, "Alice": {"Alice"}}
        if actual not in expected_keys or (role is not None and role != actual):
            raise ValueError("configuration belongs to a different role")
        if set(data["key_files"]) != expected_keys[actual]:
            raise ValueError("role must receive only its required keys")
        keys = {
            name: unb64((path.parent / value).read_text(encoding="ascii").strip())
            for name, value in data["key_files"].items()
        }
        if any(len(value) != 32 for value in keys.values()):
            raise ValueError("32-byte keys required")
        addresses = {}
        for name in ("KDC", "Bob"):
            item = data["addresses"][name]
            if item["host"] != "127.0.0.1" or type(item["port"]) is not int:
                raise ValueError("lab requires localhost TCP addresses")
            if not 1 <= item["port"] <= 65535:
                raise ValueError("invalid port")
            addresses[name] = (item["host"], item["port"])
        if addresses["KDC"] == addresses["Bob"]:
            raise ValueError("KDC and Bob require different ports")
        options = {name: data[name] for name in ("ticket_ttl", "clock_skew", "timeout")}
        for name, value in options.items():
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("invalid timing configuration")
            if value < 0 or (name != "clock_skew" and value == 0):
                raise ValueError("invalid timing configuration")
        return cls(
            actual, addresses, keys, (path.parent / data["output"]).resolve(), **options
        )


def initialize(directory: Path, **options) -> dict[str, Path]:
    directory = Path(directory).resolve()
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("output directory must be new or empty")
    directory.mkdir(parents=True, exist_ok=True)
    reserved = []
    try:
        for _ in range(2):
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            reserved.append(sock)
        addresses = {
            name: {"host": "127.0.0.1", "port": sock.getsockname()[1]}
            for name, sock in zip(("KDC", "Bob"), reserved, strict=True)
        }
    finally:
        for sock in reserved:
            sock.close()
    secret_dir = directory / "secrets"
    secret_dir.mkdir()
    for name in ("Alice", "Bob"):
        key_path = secret_dir / f"{name}.key"
        key_path.write_text(b64(secrets.token_bytes(32)) + "\n", encoding="ascii")
        key_path.chmod(0o600)
    paths = {}
    for role, names in (
        ("KDC", ("Alice", "Bob")),
        ("Bob", ("Bob",)),
        ("Alice", ("Alice",)),
    ):
        data = {
            "role": role,
            "addresses": addresses,
            "key_files": {name: f"secrets/{name}.key" for name in names},
            "output": "trace",
            "ticket_ttl": 120.0,
            "clock_skew": 5.0,
            "timeout": 2.0,
            **options,
        }
        paths[role] = directory / f"{role.lower()}.json"
        paths[role].write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        Config.load(paths[role], role)
    return paths
