"""Key Server TCP: tuần tự hóa thay đổi nhóm, chờ ACK trước multicast."""

import queue
import secrets
import socket
import threading
import uuid

from .crypto import seal
from .lkh import KeyTree, fingerprint
from .policy import Policy
from .protocol import Channel, ignore_controller_signals, recv_frame, send_frame
from .trace import Trace

ACK_TIMEOUT = 6


class Peer:
    def __init__(self, member, channel):
        self.member, self.channel = member, channel
        self.pending = {}
        self.lock = threading.Lock()

    def expect(self, message):
        token = uuid.uuid4().hex
        result = queue.Queue(maxsize=1)
        with self.lock:
            self.pending[token] = result
        try:
            self.channel.send({**message, "ack_id": token})
        except Exception:
            with self.lock:
                self.pending.pop(token, None)
            raise
        return token, result

    def acknowledge(self, message):
        with self.lock:
            result = self.pending.pop(message.get("ack_id"), None)
        if result:
            result.put(message)


class KeyServer:
    def __init__(self, config):
        from .crypto import unb64

        self.tree = KeyTree(config.get("capacity", 8))
        self.credentials = {int(k): unb64(v) for k, v in config["credentials"].items()}
        self.roles = {int(k): v for k, v in config["roles"].items()}
        self.policy = Policy(config.get("demo_time"))
        self.trace = Trace(config.get("trace"))
        self.lock = threading.RLock()
        self.peers = {}
        self.healthy = True
        self.sequence = 0
        self.stop = threading.Event()
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind((config.get("host", "127.0.0.1"), config.get("port", 0)))
        self.listener.listen()
        self.listener.settimeout(0.25)
        self.address = self.listener.getsockname()
        self.sockets, self.threads = set(), []
        self.connections_lock = threading.Lock()

    def _start(self, target, *args):
        thread = threading.Thread(target=target, args=args, daemon=True)
        with self.connections_lock:
            self.threads.append(thread)
        thread.start()

    def serve(self):
        self.trace.log(
            "INITIALIZED", capacity=self.tree.capacity, height=self.tree.height
        )
        try:
            while not self.stop.is_set():
                try:
                    sock, _ = self.listener.accept()
                except TimeoutError:
                    continue
                except OSError:
                    break
                with self.connections_lock:
                    self.sockets.add(sock)
                self._start(self._connection, sock)
        finally:
            self.close()

    def close(self):
        was_stopped = self.stop.is_set()
        self.stop.set()
        self.listener.close()
        with self.connections_lock:
            sockets = list(self.sockets)
        for sock in sockets:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
        if not was_stopped:
            self.trace.log("STOPPED")

    def _connection(self, sock):
        peer = None
        try:
            sock.settimeout(ACK_TIMEOUT)
            member = recv_frame(sock)["member"]
            if type(member) is not int or member not in self.credentials:
                raise ValueError("UNKNOWN_MEMBER")
            session = secrets.token_hex(16)
            send_frame(sock, {"session": session})
            channel = Channel(
                sock, self.credentials[member], member, session, server=True
            )
            hello = channel.receive()
            if hello != {"type": "HELLO"}:
                raise ValueError("HELLO_REQUIRED")
            peer = Peer(member, channel)
            with self.lock:
                if member in self.peers:
                    raise ValueError("ALREADY_CONNECTED")
                self.peers[member] = peer
                channel.send(
                    {
                        "type": "WELCOME",
                        "epoch": self.tree.epoch,
                        "keys": self.tree.holdings(member)
                        if member in self.tree.members
                        else [],
                        "role": self.roles.get(member),
                        "active": member in self.tree.members,
                    }
                )
            sock.settimeout(None)
            self.trace.log("CONNECTED", member=member)
            while not self.stop.is_set():
                message = channel.receive()
                if message.get("type") == "ACK":
                    peer.acknowledge(message)
                elif message.get("type") == "REQUEST":
                    self._start(self._request, peer, message)
                else:
                    raise ValueError("UNEXPECTED_MESSAGE")
        except Exception as exc:
            self.trace.log(
                "CONNECTION_CLOSED",
                member=peer.member if peer else None,
                reason=type(exc).__name__,
            )
        finally:
            if peer:
                with self.lock:
                    if self.peers.get(peer.member) is peer:
                        self.peers.pop(peer.member)
            with self.connections_lock:
                self.sockets.discard(sock)
            sock.close()

    def _deliver(self, recipients, message, expect_root=False, expected_text=None):
        waiting = []
        try:
            for member in recipients:
                peer = self.peers.get(member)
                if peer is None:
                    raise RuntimeError(f"MEMBER_OFFLINE:{member}")
                token, result = peer.expect(message)
                waiting.append((peer, token, result))
            responses = {}
            for peer, _, result in waiting:
                response = result.get(timeout=ACK_TIMEOUT)
                if response.get("ok") is not True:
                    raise RuntimeError(f"CLIENT_REJECTED:{peer.member}")
                if expect_root and response.get("root") != fingerprint(
                    self.tree.keys[0][1]
                ):
                    raise RuntimeError(f"ROOT_MISMATCH:{peer.member}")
                if expected_text is not None and response.get("text") != expected_text:
                    raise RuntimeError(f"PLAINTEXT_MISMATCH:{peer.member}")
                responses[peer.member] = response
            return responses
        finally:
            for peer, token, _ in waiting:
                with peer.lock:
                    peer.pending.pop(token, None)

    def _request(self, peer, request):
        with self.lock:
            before = self.tree.epoch
            try:
                if not self.healthy:
                    raise RuntimeError("KEY_STATE_UNCERTAIN_RESTART_REQUIRED")
                result = self._execute(peer, request)
                response = {
                    "type": "RESULT",
                    "request_id": request["request_id"],
                    **result,
                }
            except Exception as exc:
                if self.tree.epoch != before:
                    self.healthy = False
                reason = (
                    str(exc)
                    if isinstance(exc, (ValueError, RuntimeError))
                    else type(exc).__name__
                )
                self.trace.log("REQUEST_FAILED", member=peer.member, reason=reason)
                response = {
                    "type": "RESULT",
                    "request_id": request.get("request_id"),
                    "ok": False,
                    "reason": reason,
                }
            try:
                peer.channel.send(response)
            except OSError:
                pass

    def _execute(self, peer, request):
        member, op = peer.member, request["op"]
        if op in ("JOIN", "LEAVE"):
            # Kiểm tra khả năng phân phối trước khi thay đổi cây.
            if any(m not in self.peers for m in self.tree.members):
                raise RuntimeError("ACTIVE_MEMBER_OFFLINE")
            plan = self.tree.join(member) if op == "JOIN" else self.tree.leave(member)
            packet = plan.message()
            if op == "JOIN":
                self._deliver(
                    [member],
                    {
                        "type": "BOOTSTRAP",
                        "epoch": self.tree.epoch,
                        "keys": self.tree.holdings(member),
                    },
                    expect_root=True,
                )
            acks = self._deliver(plan.recipients, packet, expect_root=True)
            self.trace.log(
                "REKEY_COMMITTED",
                kind=op,
                member=member,
                epoch=plan.epoch,
                encrypted_blocks=len(plan.blocks),
                changed_nodes=plan.changed_nodes,
                recipients=plan.recipients,
                acknowledged=sorted(acks),
                encrypted_packet=packet,
            )
            return {
                "ok": True,
                "epoch": plan.epoch,
                "block_count": len(plan.blocks),
                "rekey": packet,
                "recipients": plan.recipients,
                "root": fingerprint(self.tree.keys[0][1]),
            }
        if op == "MULTICAST":
            evaluated_time = self.policy.now()
            active = member in self.tree.members
            role = self.roles.get(member)
            action = request.get("action")
            allowed, reason = self.policy.evaluate(
                active, role, action, now=evaluated_time
            )
            policy_result = {
                "subject": member,
                "active": active,
                "role": role,
                "action": action,
                "time": evaluated_time.isoformat(),
                "timezone": "Asia/Saigon",
                "window": "08:00:00-18:00:00",
                "allowed": allowed,
                "reason": reason,
            }
            self.trace.log(
                "ABAC",
                member=member,
                role=role,
                action=action,
                evaluated_time=policy_result["time"],
                allowed=allowed,
                reason=reason,
            )
            if not allowed:
                return {
                    "ok": False,
                    "reason": reason,
                    "dispatched": False,
                    "policy": policy_result,
                }
            if (
                not isinstance(request.get("payload"), str)
                or len(request["payload"]) > 8192
            ):
                raise ValueError("INVALID_PAYLOAD")
            self.sequence += 1
            root_version, root = self.tree.keys[0]
            envelope = seal(
                root,
                {"text": request["payload"]},
                {
                    "purpose": "MULTICAST",
                    "epoch": root_version,
                    "sequence": self.sequence,
                },
            )
            recipients = sorted(self.tree.members)
            acks = self._deliver(
                recipients,
                {"type": "MULTICAST", "envelope": envelope},
                expected_text=request["payload"],
            )
            self.trace.log(
                "MULTICAST_DELIVERED",
                member=member,
                recipients=recipients,
                sequence=self.sequence,
                encrypted_packet=envelope,
            )
            return {
                "ok": True,
                "dispatched": True,
                "envelope": envelope,
                "recipients": recipients,
                "received": {str(m): a["text"] for m, a in acks.items()},
                "policy": policy_result,
            }
        raise ValueError("UNKNOWN_OPERATION")


def server_worker(config, control):
    ignore_controller_signals()
    server = None
    try:
        server = KeyServer(config)
        thread = threading.Thread(target=server.serve, daemon=True)
        thread.start()
        control.send({"ok": True, "address": server.address})
        control.recv()
        server.close()
        thread.join(8)
        with server.connections_lock:
            threads = list(server.threads)
        for worker in threads:
            worker.join(8)
        control.send(
            {"ok": not thread.is_alive() and not any(t.is_alive() for t in threads)}
        )
    except Exception as exc:
        control.send({"ok": False, "reason": str(exc)})
    finally:
        if server:
            server.close()
        control.close()
