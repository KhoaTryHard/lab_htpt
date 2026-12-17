"""Mỗi client giữ cache trong RAM của chính tiến trình đó."""

import time
from dataclasses import dataclass

from .protocol import LabError, decode_data, encode_data, rpc


@dataclass
class CacheEntry:
    data: bytes
    attrs: dict
    validated_at: float
    opened: bool = True
    dirty: bool = False


class Client:
    def __init__(self, address, client_id, ttl=3.0, trace=None, clock=time.monotonic):
        if not 0 < ttl <= 60:
            raise ValueError("TTL must be > 0 and <= 60 seconds")
        self.address = address
        self.client_id = client_id
        self.ttl = ttl
        self.trace = trace
        self.clock = clock
        self.cache: dict[str, CacheEntry] = {}
        self.current = None
        self.rpc_counts: dict[str, int] = {}

    def event(self, name, **fields):
        if self.trace:
            self.trace.record(name, **fields)

    def remote(self, op, **fields):
        self.rpc_counts[op] = self.rpc_counts.get(op, 0) + 1
        return rpc(self.address, op, trace=self.trace, **fields)

    def fetch(self, handle):
        result = self.remote("READ", handle=handle)
        # Data và attrs được server lấy trong cùng khóa, tránh cache gán sai mtime.
        return CacheEntry(
            decode_data(result["data_b64"]), result["attrs"], self.clock()
        )

    def entry(self, handle):
        if not isinstance(handle, str) or handle not in self.cache:
            raise LabError("NOT_OPEN", "OPEN the file before accessing the local cache")
        entry = self.cache[handle]
        if not entry.opened:
            raise LabError("NOT_OPEN", "The file is closed")
        return entry

    def execute(self, command: dict) -> dict:
        handle = command.get("handle", self.current)
        match command.get("op"):
            case "LOOKUP":
                return self.remote("LOOKUP", path=command["path"])
            case "OPEN":
                return self._open(command["path"])
            case "READ":
                return self._read(handle)
            case "WRITE":
                return self._write(handle, command["data_b64"])
            case "CLOSE":
                return self._close(handle)
            case "CLEAR_CACHE":
                return self._clear_cache()
            case "STATUS":
                return self._status()
            case "SERVER_STATUS":
                return self.remote("STATUS")
            case "FAIL_DATANODE":
                return self.remote("FAIL_DATANODE", node=command["node"])
            case op:
                raise LabError("BAD_OPERATION", f"Unknown client operation: {op}")

    def _open(self, path: str) -> dict:
        handle = self.remote("LOOKUP", path=path)["handle"]
        previous = self.cache.get(handle)
        if previous and previous.opened:
            raise LabError("ALREADY_OPEN", "CLOSE the file before reopening")
        attrs = self.remote("GETATTR", handle=handle)
        refetched = previous is None or previous.attrs["mtime"] != attrs["mtime"]
        if refetched:
            entry = self.fetch(handle)
            self.cache[handle] = entry
        else:
            entry = previous
            entry.attrs = attrs
            entry.validated_at = self.clock()
            entry.opened = True
        self.current = handle
        self.event(
            "cache_open", handle=handle, mtime=entry.attrs["mtime"], refetched=refetched
        )
        return {
            **entry.attrs,
            "refetched": refetched,
            "previous_mtime": previous.attrs["mtime"] if previous else None,
        }

    def _read(self, handle: str | None) -> dict:
        entry = self.entry(handle)
        previous_mtime = entry.attrs["mtime"]
        expired = self.clock() - entry.validated_at >= self.ttl
        invalidated = False
        revalidated = expired and not entry.dirty
        if revalidated:
            attrs = self.remote("GETATTR", handle=handle)
            invalidated = attrs["mtime"] != previous_mtime
            if invalidated:
                entry = self.fetch(handle)
                self.cache[handle] = entry
            else:
                entry.validated_at = self.clock()
        self.event(
            "cache_read",
            handle=handle,
            previous_mtime=previous_mtime,
            mtime=entry.attrs["mtime"],
            revalidated=revalidated,
            invalidated=invalidated,
            dirty=entry.dirty,
        )
        return {
            "data_b64": encode_data(entry.data),
            "attrs": entry.attrs.copy(),
            "previous_mtime": previous_mtime,
            "ttl_expired": expired,
            "revalidated": revalidated,
            "invalidated": invalidated,
            "dirty": entry.dirty,
        }

    def _write(self, handle: str | None, data_b64: str) -> dict:
        entry = self.entry(handle)
        entry.data = decode_data(data_b64)
        entry.dirty = True
        self.event("write_buffered", handle=handle, size=len(entry.data))
        return {
            "buffered": True,
            "handle": handle,
            "size": len(entry.data),
            "server_mtime": entry.attrs["mtime"],
        }

    def _close(self, handle: str | None) -> dict:
        entry = self.entry(handle)
        flushed = entry.dirty
        if flushed:
            attrs = self.remote(
                "WRITE", handle=handle, data_b64=encode_data(entry.data)
            )
            # Lỗi RPC giữ nguyên dirty/opened; không tự retry thao tác ghi.
            entry.attrs = attrs
            entry.validated_at = self.clock()
            entry.dirty = False
        entry.opened = False
        self.event(
            "cache_close", handle=handle, flushed=flushed, mtime=entry.attrs["mtime"]
        )
        return {**entry.attrs, "flushed": flushed}

    def _clear_cache(self) -> dict:
        if any(entry.opened for entry in self.cache.values()):
            raise LabError("FILE_OPEN", "Close every file before clearing cache")
        self.cache.clear()
        self.current = None
        return {"cleared": True}

    def _status(self) -> dict:
        return {
            "client_id": self.client_id,
            "rpc_counts": self.rpc_counts.copy(),
            "cache": {
                key: {
                    "mtime": entry.attrs["mtime"],
                    "opened": entry.opened,
                    "dirty": entry.dirty,
                    "ttl_remaining": max(
                        0, self.ttl - (self.clock() - entry.validated_at)
                    ),
                }
                for key, entry in self.cache.items()
            },
        }
