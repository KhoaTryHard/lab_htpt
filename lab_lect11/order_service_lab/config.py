"""Cấu hình JWT cục bộ; chỉ lưu khóa trong thư mục runtime được bỏ qua bởi Git."""

import json
import secrets
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    secret: str
    issuer: str = "lect11-lab"
    audience: str = "order-service"
    token_seconds: int = 900

    @classmethod
    def fresh(cls):
        return cls(secret=secrets.token_hex(32))

    @classmethod
    def load(cls, path: Path):
        data = json.loads(path.read_text(encoding="utf-8"))
        result = cls(**data)
        if (
            not isinstance(result.secret, str)
            or len(result.secret) < 64
            or not isinstance(result.issuer, str)
            or not result.issuer
            or not isinstance(result.audience, str)
            or not result.audience
            or type(result.token_seconds) is not int
            or result.token_seconds <= 0
        ):
            raise ValueError("Invalid JWT configuration")
        return result

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(asdict(self), stream, indent=2)
            stream.write("\n")
        path.chmod(0o600)
