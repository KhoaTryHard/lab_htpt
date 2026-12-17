"""Client TCP; khóa và snapshot kiểm chứng chỉ tồn tại trong tiến trình client."""

import copy
import queue
import socket
import threading
import uuid

from cryptography.exceptions import InvalidTag

from .crypto import open_sealed, unb64
from .lkh import KeyRing
from .protocol import Channel, ignore_controller_signals, recv_frame, send_frame
from .trace import Trace


class GroupClient:
    def __init__(self, config):
        self.member = config["member"]
        self.trace = Trace(config.get("trace"))
        self.sock = socket.create_connection(tuple(config["address"]), timeout=8)
        try:
            send_frame(self.sock, {"member": self.member})
            session = recv_frame(self.sock)["session"]
            self.channel = Channel(
                self.sock, unb64(config["credential"]), self.member, session
            )
            self.channel.send({"type": "HELLO"})
            welcome = self.channel.receive()
            if welcome.get("type") != "WELCOME":
                raise ValueError("WELCOME_REQUIRED")
        except BaseException:
            self.sock.close()
            raise
        self.ring = KeyRing(welcome["keys"])
        self.active = welcome["active"]
        self.epoch = welcome["epoch"]
        self.sock.settimeout(None)
        self.pending, self.snapshots, self.deliveries = {}, {}, []
        self.lock = threading.RLock()
        self.error = None
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            while True:
                message = self.channel.receive()
                kind = message["type"]
                if kind == "RESULT":
                    with self.lock:
                        result = self.pending.get(message["request_id"])
                    if result:
                        result.put(message)
                    continue
                ack = {"type": "ACK", "ack_id": message["ack_id"], "ok": True}
                try:
                    with self.lock:
                        if kind == "BOOTSTRAP":
                            self.ring.replace(message["keys"])
                            self.active, self.epoch = True, message["epoch"]
                            ack["root"] = self.ring.root_fingerprint()
                        elif kind == "REKEY":
                            count = self.ring.apply(message)
                            self.ring.prune()
                            self.epoch = message["epoch"]
                            ack["root"] = self.ring.root_fingerprint()
                            self.trace.log(
                                "PATH_KEYS_UPDATED",
                                epoch=self.epoch,
                                decrypted_blocks=count,
                                root=ack["root"],
                            )
                        elif kind == "MULTICAST":
                            envelope = message["envelope"]
                            version, key = self.ring.current()
                            if (
                                envelope["meta"]["purpose"] != "MULTICAST"
                                or envelope["meta"]["epoch"] != version
                            ):
                                raise ValueError("STALE_ROOT")
                            value = open_sealed(key, envelope)
                            self.deliveries.append(value["text"])
                            ack["text"] = value["text"]
                            self.trace.log(
                                "MULTICAST_DECRYPTED", text=value["text"], epoch=version
                            )
                        else:
                            raise ValueError("UNEXPECTED_MESSAGE")
                except Exception as exc:
                    ack.update(ok=False, reason=type(exc).__name__)
                self.channel.send(ack)
        except Exception as exc:
            self.error = type(exc).__name__
            with self.lock:
                for pending in self.pending.values():
                    pending.put({"ok": False, "reason": "CONNECTION_CLOSED"})

    def request(self, op, **fields):
        token, result = uuid.uuid4().hex, queue.Queue()
        with self.lock:
            if self.error:
                raise RuntimeError(self.error)
            self.pending[token] = result
        try:
            self.channel.send(
                {"type": "REQUEST", "request_id": token, "op": op, **fields}
            )
            response = result.get(timeout=18)
            if response.get("ok") and op == "LEAVE":
                self.active = False
            return response
        finally:
            with self.lock:
                self.pending.pop(token, None)

    def command(self, command):
        kind = command["command"]
        if kind == "request":
            return self.request(command["op"], **command.get("fields", {}))
        with self.lock:
            if kind == "snapshot":
                self.snapshots[command["name"]] = copy.deepcopy(self.ring)
                return {"ok": True, "key_count": len(self.ring.keys)}
            if kind == "status":
                return {
                    "ok": True,
                    "member": self.member,
                    "active": self.active,
                    "key_count": len(self.ring.keys),
                    "root": self.ring.root_fingerprint(),
                    "deliveries": list(self.deliveries),
                }
            if kind == "probe":
                ring = (
                    copy.deepcopy(self.snapshots[command["snapshot"]])
                    if command.get("snapshot")
                    else copy.deepcopy(self.ring)
                )
                decrypted = 0
                for packet in command.get("rekeys", []):
                    decrypted += ring.apply(packet)
                invalid_tags = 0
                envelope = command["envelope"]
                # Thử mọi root thực sự có, kể cả khóa cũ; không chỉ so số epoch.
                for (node, _), key in ring.keys.items():
                    if node != 0:
                        continue
                    try:
                        value = open_sealed(key, envelope)
                        return {
                            "ok": True,
                            "can_decrypt": True,
                            "text": value["text"],
                            "rekey_blocks_decrypted": decrypted,
                            "invalid_tags": invalid_tags,
                        }
                    except InvalidTag:
                        invalid_tags += 1
                return {
                    "ok": True,
                    "can_decrypt": False,
                    "invalid_tags": invalid_tags,
                    "rekey_blocks_decrypted": decrypted,
                }
        raise ValueError("UNKNOWN_LOCAL_COMMAND")

    def close(self):
        self.channel.close()
        self.reader.join(3)


def client_worker(config, control):
    ignore_controller_signals()
    client = None
    try:
        client = GroupClient(config)
        control.send({"ok": True, "member": config["member"]})
        while True:
            command = control.recv()
            if command["command"] == "stop":
                break
            try:
                control.send(client.command(command))
            except Exception as exc:
                control.send({"ok": False, "reason": str(exc)})
        client.close()
        control.send({"ok": not client.reader.is_alive()})
    except Exception as exc:
        control.send({"ok": False, "reason": str(exc)})
    finally:
        if client:
            client.close()
        control.close()
