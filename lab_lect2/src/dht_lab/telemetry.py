"""Dem RPC TCP theo tung yeu cau, tach khoi tac vu bao tri va giam sat."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

rpc_counter: ContextVar[dict[str, int] | None] = ContextVar("rpc_counter", default=None)


@contextmanager
def measure_rpc() -> Iterator[dict[str, int]]:
    counter = {"count": 0}
    token = rpc_counter.set(counter)
    try:
        yield counter
    finally:
        rpc_counter.reset(token)
