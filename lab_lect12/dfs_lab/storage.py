"""VFS và lưu chunk thật; mọi thay đổi metadata được bảo vệ cùng một khóa."""

import copy
import hashlib
import os
import secrets
import threading
import time
from pathlib import Path, PurePosixPath

from .protocol import MAX_FILE, LabError

NODES = ("DataNode_1", "DataNode_2", "DataNode_3")
FILE_PATH = "/docs/file.txt"
INITIAL_DATA = (
    "Lab 12 - Distributed File Systems. Initial version. "
    "Du lieu ban dau, cache va chunk replication.\n" * 3
).encode()
UPDATED_DATA = (
    "Lab 12 - Distributed File Systems. Updated by CLIENT_2. "
    "Dữ liệu mới được flush khi CLOSE; kiểm chứng hai bản sao.\n" * 3
).encode()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FileSystem:
    def __init__(self, root: Path, chunk_size=64):
        if not isinstance(chunk_size, int) or not 1 <= chunk_size <= MAX_FILE:
            raise ValueError("chunk_size must be between 1 and 1048576")
        self.root = Path(root)
        self.chunk_size = chunk_size
        self.active = dict.fromkeys(NODES, True)
        self.paths: dict[str, str] = {}
        self.files: dict[str, dict] = {}
        self.next_chunk = 100
        self.lock = threading.RLock()
        for node in NODES:
            (self.root / node).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def normalize(path):
        if (
            not isinstance(path, str)
            or not path.startswith("/")
            or "\\" in path
            or "\x00" in path
            or ".." in PurePosixPath(path).parts
        ):
            raise LabError(
                "BAD_PATH", "Use an absolute VFS path without '..' or backslashes"
            )
        return str(PurePosixPath(path))

    def chunk_path(self, node, chunk_id):
        return self.root / node / f"chunk_{chunk_id}.bin"

    def _file(self, handle):
        if not isinstance(handle, str) or handle not in self.files:
            raise LabError("BAD_HANDLE", "Unknown FileHandle")
        return self.files[handle]

    def lookup(self, path):
        path = self.normalize(path)
        with self.lock:
            if path not in self.paths:
                raise LabError("NOT_FOUND", f"No file at {path}")
            return {"path": path, "handle": self.paths[path]}

    def attrs(self, handle):
        with self.lock:
            item = self._file(handle)
            return {k: item[k] for k in ("handle", "path", "mtime", "size")}

    def create(self, path, data=b""):
        path = self.normalize(path)
        with self.lock:
            if path in self.paths:
                raise LabError("EXISTS", f"File already exists: {path}")
            handle = "0x" + secrets.token_hex(8).upper()
            while handle in self.files:
                handle = "0x" + secrets.token_hex(8).upper()
            self.files[handle] = {
                "handle": handle,
                "path": path,
                "mtime": 0,
                "size": 0,
                "chunks": [],
            }
            try:
                self.write(handle, data)
            except BaseException:
                del self.files[handle]
                raise
            self.paths[path] = handle
            return self.attrs(handle)

    def write(self, handle, data):
        if not isinstance(data, bytes) or len(data) > MAX_FILE:
            raise LabError("FILE_TOO_LARGE", "Expected bytes, maximum size 1 MiB")
        with self.lock:
            item = self._file(handle)
            targets = [n for n in NODES if self.active[n]][:2]
            if len(targets) < 2:
                raise LabError(
                    "INSUFFICIENT_REPLICAS", "WRITE requires two active DataNodes"
                )
            new_chunks, staged = [], []
            try:
                for offset in range(0, len(data), self.chunk_size):
                    block = data[offset : offset + self.chunk_size]
                    chunk_id = self.next_chunk
                    self.next_chunk += 1
                    for node in targets:
                        destination = self.chunk_path(node, chunk_id)
                        staged.append(destination)
                        self._store(destination, block)
                    new_chunks.append(
                        {
                            "id": chunk_id,
                            "size": len(block),
                            "sha256": digest(block),
                            "nodes": targets.copy(),
                        }
                    )
            except OSError as exc:
                for destination in staged:
                    destination.unlink(missing_ok=True)
                raise LabError(
                    "STORAGE_ERROR", "Chunk write failed; old file is preserved"
                ) from exc
            old_chunks = item["chunks"]
            item.update(
                chunks=new_chunks,
                size=len(data),
                mtime=max(time.time_ns(), item["mtime"] + 1),
            )
            # Metadata chỉ công bố sau khi tất cả chunk mới có đủ hai bản.
            for chunk in old_chunks:
                for node in chunk["nodes"]:
                    if self.active[node]:
                        try:
                            self.chunk_path(node, chunk["id"]).unlink(missing_ok=True)
                        except OSError:
                            pass  # Chunk cũ không còn được metadata tham chiếu.
            return self.attrs(handle)

    @staticmethod
    def _store(destination, data):
        temporary = destination.with_suffix(".tmp")
        try:
            with temporary.open("wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)

    def _valid(self, chunk, node):
        if not self.active[node]:
            return None
        try:
            data = self.chunk_path(node, chunk["id"]).read_bytes()
        except OSError:
            return None
        return (
            data
            if len(data) == chunk["size"] and digest(data) == chunk["sha256"]
            else None
        )

    def read(self, handle):
        with self.lock:
            item = self._file(handle)
            blocks = []
            for chunk in item["chunks"]:
                block = next(
                    (
                        data
                        for n in chunk["nodes"]
                        if (data := self._valid(chunk, n)) is not None
                    ),
                    None,
                )
                if block is None:
                    raise LabError(
                        "DATA_UNAVAILABLE", f"No valid replica for Chunk {chunk['id']}"
                    )
                blocks.append(block)
            return b"".join(blocks), self.attrs(handle)

    def fail_node(self, node):
        with self.lock:
            if node not in NODES:
                raise LabError("BAD_NODE", "Unknown DataNode")
            self.active[node] = False
            repairs = []
            for item in self.files.values():
                for chunk in item["chunks"]:
                    healthy = [
                        n for n in chunk["nodes"] if self._valid(chunk, n) is not None
                    ]
                    if len(healthy) == 1:
                        source = healthy[0]
                        for target in NODES:
                            if self.active[target] and target not in healthy:
                                try:
                                    self._store(
                                        self.chunk_path(target, chunk["id"]),
                                        self._valid(chunk, source),
                                    )
                                except OSError:
                                    continue
                                if self._valid(chunk, target) is not None:
                                    healthy.append(target)
                                    repairs.append(
                                        {
                                            "chunk_id": chunk["id"],
                                            "source": source,
                                            "target": target,
                                            "restored": True,
                                        }
                                    )
                                    break
                    # Loại node lỗi khỏi vị trí hợp lệ; không lấy file ở node đã fail.
                    chunk["nodes"] = healthy
            status = self.status()
            return {
                "failed_node": node,
                "repairs": repairs,
                "under_replicated": status["under_replicated"],
            }

    def status(self):
        with self.lock:
            items = copy.deepcopy(list(self.files.values()))
            under = []
            for item in items:
                for chunk in item["chunks"]:
                    chunk["healthy_nodes"] = [
                        n for n in chunk["nodes"] if self._valid(chunk, n) is not None
                    ]
                    if len(chunk["healthy_nodes"]) < 2:
                        under.append(chunk["id"])
            return {
                "nodes": self.active.copy(),
                "chunk_size": self.chunk_size,
                "files": items,
                "under_replicated": under,
            }
