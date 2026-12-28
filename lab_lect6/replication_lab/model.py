"""Gifford với mỗi replica có một phiếu. Các thao tác được tuần tự hóa."""

from dataclasses import dataclass
from collections.abc import Iterable


@dataclass(frozen=True)
class Policy:
    n: int
    nr: int
    nw: int

    def __post_init__(self):
        if any(
            type(x) is not int or not 1 <= x <= self.n
            for x in (self.n, self.nr, self.nw)
        ):
            raise ValueError("N, NR, NW phải nguyên dương và NR, NW không vượt N")
        if self.nr + self.nw <= self.n:
            raise ValueError("Thiếu giao đọc/ghi (cần NR + NW > N)")
        if 2 * self.nw <= self.n:
            raise ValueError("Thiếu đa số ghi (cần 2 × NW > N)")


@dataclass(frozen=True)
class Record:
    version: int
    value: str


class Unavailable(RuntimeError):
    """Không thu đủ phiếu. Chưa thay đổi dữ liệu."""


class Store:
    def __init__(self, policy: Policy):
        self.policy = policy
        self.replicas: dict[int, dict[str, Record]] = {
            i: {} for i in range(1, policy.n + 1)
        }
        self.down: set[int] = set()
        self.version = 0

    def _check(self, ids: tuple[int, ...]):
        if any(type(i) is not int or i not in self.replicas for i in ids):
            raise ValueError("ID replica nằm ngoài 1..N")
        if len(ids) != len(set(ids)):
            raise ValueError("Không được đếm lặp phiếu")

    def crash(self, *ids: int):
        self._check(ids)
        self.down.update(ids)

    def recover(self, i: int):
        # Chỉ sao chép sau khi có quorum đọc từ các node còn sống.
        self._check((i,))
        if i not in self.down:
            raise ValueError("Replica đang hoạt động")
        sources = self._votes(self.policy.nr, None)
        keys = {k for j in sources for k in self.replicas[j]}
        self.replicas[i] = {
            k: max(
                (self.replicas[j][k] for j in sources if k in self.replicas[j]),
                key=lambda r: r.version,
            )
            for k in keys
        }
        self.down.remove(i)
        return sources

    def restart(self, i: int):
        """Khởi động lại với bản lưu cũ, cho phép quorum hoạt động trở lại."""
        self._check((i,))
        self.down.remove(i)

    def _votes(self, required: int, targets: Iterable[int] | None):
        ids = tuple(self.replicas if targets is None else targets)
        self._check(ids)
        live = tuple(i for i in ids if i not in self.down)
        if len(live) < required:
            raise Unavailable(f"chỉ có {len(live)}/{required} phiếu")
        return live[:required]

    def put(self, key: str, value: str, targets: Iterable[int] | None = None):
        voters = self._votes(self.policy.nw, targets)
        self.version += 1
        record = Record(self.version, value)
        for i in voters:
            self.replicas[i][key] = record
        return record, voters

    def get(self, key: str, targets: Iterable[int] | None = None):
        voters = self._votes(self.policy.nr, targets)
        replies = {i: self.replicas[i].get(key) for i in voters}
        newest = max(
            (r for r in replies.values() if r is not None),
            key=lambda r: r.version,
            default=None,
        )
        return newest, replies
