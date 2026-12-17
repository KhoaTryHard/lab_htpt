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
        return CacheEntry(decode_data(result["data_b64"]), result["attrs"], self.clock())

    def entry(self, handle):
        if not isinstance(handle, str) or handle not in self.cache:
            raise LabError("NOT_OPEN", "OPEN the file before accessing the local cache")
        entry = self.cache[handle]
        if not entry.opened:
            raise LabError("NOT_OPEN", "The file is closed")
        return entry

    def execute(self, command):
        op = command.get("op")
        handle = command.get("handle", self.current)
        if op == "LOOKUP":
            return self.remote("LOOKUP", path=command["path"])
        if op == "OPEN":
            handle = self.remote("LOOKUP", path=command["path"])["handle"]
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
            self.event("cache_open", handle=handle, mtime=entry.attrs["mtime"], refetched=refetched)
            return {**entry.attrs, "refetched": refetched,
                    "previous_mtime": previous.attrs["mtime"] if previous else None}
        if op == "READ":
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
            self.event("cache_read", handle=handle, previous_mtime=previous_mtime,
                       mtime=entry.attrs["mtime"], revalidated=revalidated,
                       invalidated=invalidated, dirty=entry.dirty)
            return {"data_b64": encode_data(entry.data), "attrs": entry.attrs.copy(),
                    "previous_mtime": previous_mtime, "ttl_expired": expired,
                    "revalidated": revalidated, "invalidated": invalidated,
                    "dirty": entry.dirty}
        if op == "WRITE":
            entry = self.entry(handle)
            entry.data = decode_data(command["data_b64"])
            entry.dirty = True
            self.event("write_buffered", handle=handle, size=len(entry.data))
            return {"buffered": True, "handle": handle, "size": len(entry.data),
                    "server_mtime": entry.attrs["mtime"]}
        if op == "CLOSE":
            entry = self.entry(handle)
            flushed = entry.dirty
            if flushed:
                attrs = self.remote("WRITE", handle=handle, data_b64=encode_data(entry.data))
                # Lỗi RPC giữ nguyên dirty/opened; không tự retry thao tác ghi.
                entry.attrs = attrs
                entry.validated_at = self.clock()
                entry.dirty = False
            entry.opened = False
            self.event("cache_close", handle=handle, flushed=flushed, mtime=entry.attrs["mtime"])
            return {**entry.attrs, "flushed": flushed}
        if op == "CLEAR_CACHE":
            if any(entry.opened for entry in self.cache.values()):
                raise LabError("FILE_OPEN", "Close every file before clearing cache")
            self.cache.clear()
            self.current = None
            return {"cleared": True}
        if op == "STATUS":
            return {"client_id": self.client_id, "rpc_counts": self.rpc_counts.copy(),
                    "cache": {key: {"mtime": entry.attrs["mtime"], "opened": entry.opened,
                                    "dirty": entry.dirty,
                                    "ttl_remaining": max(0, self.ttl - (self.clock() - entry.validated_at))}
                              for key, entry in self.cache.items()}}
        if op == "SERVER_STATUS":
            return self.remote("STATUS")
        if op == "FAIL_DATANODE":
            return self.remote("FAIL_DATANODE", node=command["node"])
        raise LabError("BAD_OPERATION", f"Unknown client operation: {op}")
