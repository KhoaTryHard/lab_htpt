"""Cây heap nhị phân: root=0; leaf=capacity-1+slot. Chỉ server giữ toàn cây."""

import hashlib
import math
from dataclasses import dataclass

from .crypto import b64, new_key, open_sealed, seal, unb64


def ancestors(node):
    result = []
    while node:
        node = (node - 1) // 2
        result.append(node)
    return result


def key_record(node, version, key):
    return {"Node_ID": node, "Version": version, "New_KEK": b64(key)}


def fingerprint(key):
    return hashlib.sha256(key).hexdigest()


@dataclass
class RekeyPlan:
    kind: str
    member: int
    epoch: int
    blocks: list
    recipients: list
    changed_nodes: list

    def message(self):
        return {
            "type": "REKEY",
            "MSG_TYPE": self.kind,
            "REKEY_NODE_ID": 0,
            "epoch": self.epoch,
            "blocks": self.blocks,
        }


class KeyTree:
    def __init__(self, capacity=8, active=None):
        if capacity < 2 or capacity & (capacity - 1):
            raise ValueError("capacity must be a power of two >= 2")
        self.capacity = capacity
        self.height = int(math.log2(capacity))
        self.epoch = 0
        self.keys = {n: (0, new_key()) for n in range(2 * capacity - 1)}
        self.members = {
            i: capacity + i - 2
            for i in (range(1, capacity + 1) if active is None else active)
        }
        if any(not 1 <= i <= capacity for i in self.members):
            raise ValueError("invalid initial member")

    def holdings(self, member):
        leaf = self.members[member]
        return [key_record(n, *self.keys[n]) for n in [leaf, *ancestors(leaf)]]

    def _occupied(self, node):
        return any(
            node == leaf or node in ancestors(leaf) for leaf in self.members.values()
        )

    def _rotate(self, node):
        self.keys[node] = (self.epoch, new_key())

    def _block(self, wrapping_node, wrapping_key, nodes):
        version, key = wrapping_key
        meta = {
            "purpose": "REKEY",
            "epoch": self.epoch,
            "wrapping_node": wrapping_node,
            "wrapping_version": version,
        }
        return seal(key, [key_record(n, *self.keys[n]) for n in nodes], meta)

    def join(self, member):
        if member in self.members:
            raise ValueError("ALREADY_MEMBER")
        if len(self.members) == self.capacity:
            raise ValueError("TREE_FULL")
        if not 1 <= member <= self.capacity:
            raise ValueError("UNKNOWN_MEMBER")
        leaf = self.capacity + member - 2
        path = ancestors(leaf)
        self.epoch += 1
        self._rotate(leaf)
        for node in path:
            self._rotate(node)
        blocks = []
        child = leaf
        # Mỗi sibling subtree nhận một mảng tất cả khóa tổ tiên nó cần.
        for index, node in enumerate(path):
            sibling = child + 1 if child % 2 else child - 1
            if self._occupied(sibling):
                blocks.append(self._block(sibling, self.keys[sibling], path[index:]))
            child = node
        recipients = sorted(self.members)
        self.members[member] = leaf
        return RekeyPlan("JOIN", member, self.epoch, blocks, recipients, [leaf, *path])

    def leave(self, member):
        if member not in self.members:
            raise ValueError("NOT_MEMBER")
        leaf = self.members.pop(member)
        path = ancestors(leaf)
        self.epoch += 1
        blocks, changed = [], list(path)
        sibling = leaf + 1 if leaf % 2 else leaf - 1
        # Biến thể bám slide: xoay cả khóa lá của sibling còn hoạt động.
        if self._occupied(sibling):
            old = self.keys[sibling]
            self._rotate(sibling)
            changed.append(sibling)
            blocks.append(self._block(sibling, old, [sibling]))
        for node in path:
            self._rotate(node)
            for child in (2 * node + 1, 2 * node + 2):
                if self._occupied(child):
                    blocks.append(self._block(child, self.keys[child], [node]))
        return RekeyPlan(
            "LEAVE", member, self.epoch, blocks, sorted(self.members), changed
        )


class KeyRing:
    def __init__(self, records=()):
        self.keys = {}
        self.replace(records)

    def replace(self, records):
        self.keys = {(r["Node_ID"], r["Version"]): unb64(r["New_KEK"]) for r in records}

    def current(self, node=0):
        matches = [(v, k) for (n, v), k in self.keys.items() if n == node]
        if not matches:
            raise ValueError("NO_KEY")
        return max(matches, key=lambda item: item[0])

    def apply(self, message):
        decrypted = 0
        # Block được sắp từ dưới lên; có thể dùng khóa vừa giải mã.
        for block in message["blocks"]:
            meta = block["meta"]
            key = self.keys.get((meta["wrapping_node"], meta["wrapping_version"]))
            if key is None:
                continue
            records = open_sealed(key, block)
            for r in records:
                self.keys[(r["Node_ID"], r["Version"])] = unb64(r["New_KEK"])
            decrypted += 1
        return decrypted

    def prune(self):
        self.keys = {
            nv: k for nv, k in self.keys.items() if nv[1] == self.current(nv[0])[0]
        }

    def root_fingerprint(self):
        return fingerprint(self.current()[1])
