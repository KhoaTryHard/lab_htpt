"""KDC va Bob chay doc lap; chi nhan RPC sau khi hoan tat challenge."""

import os
import secrets
import socketserver
import sys
import threading
import time

from .config import Config
from .crypto import Rejected, b64, nonce, open_envelope, seal, unb64, valid_nonce
from .model import ReplayWindow, Store, check_lifetime
from .protocol import recv_frame, send_frame
from .trace import Trace


class Service(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, config: Config):
        self.config = config
        self.trace = Trace(config.output, config.role)
        self.store = Store()
        self.used_tickets = {}
        self.ticket_lock = threading.Lock()
        super().__init__(config.addresses[config.role], Handler)

    def reserve_ticket(self, sid: str, expires: float):
        with self.ticket_lock:
            now = time.time()
            self.used_tickets = {k: v for k, v in self.used_tickets.items() if v > now}
            if sid in self.used_tickets:
                raise Rejected("TICKET_REPLAY")
            self.used_tickets[sid] = expires


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(self.server.config.timeout)
        self.sid = None
        try:
            message = recv_frame(self.request)
            if message == {"type": "PING"}:
                send_frame(
                    self.request,
                    {
                        "ready": True,
                        "role": self.server.config.role,
                        "pid": os.getpid(),
                    },
                )
            elif self.server.config.role == "KDC":
                self.kdc(message)
            else:
                self.bob(message)
        except Rejected as exc:
            self.server.trace.event("rejected", reason=exc.reason, session_id=self.sid)
        except TimeoutError:
            self.server.trace.event("rejected", reason="TIMEOUT", session_id=self.sid)
        except EOFError:
            self.server.trace.event("connection_closed", session_id=self.sid)
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            OverflowError,
            RecursionError,
        ):
            self.server.trace.event("rejected", reason="BAD_FRAME", session_id=self.sid)

    def kdc(self, message):
        if (
            set(message) != {"type", "client", "server", "nonce"}
            or message.get("type") != "KDC_REQUEST"
            or message.get("client") != "Alice"
            or message.get("server") != "Bob"
            or not valid_nonce(message.get("nonce"))
        ):
            raise Rejected("KDC_REQUEST")
        config = self.server.config
        self.sid = nonce()
        session_key = secrets.token_bytes(32)
        issued = time.time()
        ticket = {
            "client": "Alice",
            "server": "Bob",
            "session_id": self.sid,
            "session_key": b64(session_key),
            "issued_at": issued,
            "expires_at": issued + config.ticket_ttl,
        }
        encrypted_ticket = seal(
            config.keys["Bob"], ticket, "TICKET", self.sid, "kdc:bob"
        )
        reply = seal(
            config.keys["Alice"],
            {**ticket, "nonce": message["nonce"], "ticket": encrypted_ticket},
            "KDC_REPLY",
            self.sid,
            "kdc:alice",
        )
        self.server.trace.event(
            "ticket_generated", session_id=self.sid, ra=message["nonce"]
        )
        send_frame(self.request, reply)

    def bob(self, message):
        ticket, key, proof = self._open_ticket(message)
        received = self._authenticate(
            key, ticket, proof, message["proof"]["meta"]["nonce"]
        )
        self._rpc_loop(key, ticket, received)

    def _open_ticket(self, message: dict) -> tuple[dict, bytes, dict]:
        if set(message) != {"type", "ticket", "proof"} or message["type"] != "OPEN":
            raise Rejected("HANDSHAKE_REQUIRED")
        config = self.server.config
        ticket = open_envelope(
            config.keys["Bob"], message["ticket"], "TICKET", "kdc:bob"
        )
        self.sid = ticket.get("session_id")
        if (
            ticket.get("client") != "Alice"
            or ticket.get("server") != "Bob"
            or not valid_nonce(self.sid)
            or message["ticket"]["meta"]["session_id"] != self.sid
        ):
            raise Rejected("BAD_TICKET")
        check_lifetime(ticket, config.clock_skew)
        key = unb64(ticket["session_key"])
        if len(key) != 32:
            raise Rejected("BAD_TICKET")
        proof = open_envelope(
            key, message["proof"], "OPEN_PROOF", "alice:bob", self.sid
        )
        if (
            proof.get("client") != "Alice"
            or proof.get("server") != "Bob"
            or not valid_nonce(proof.get("ra"))
        ):
            raise Rejected("IDENTITY")
        if message["proof"]["meta"]["sequence"] != 0:
            raise Rejected("CONTEXT")
        return ticket, key, proof

    def _authenticate(
        self, key: bytes, ticket: dict, proof: dict, opening_nonce: str
    ) -> ReplayWindow:
        self.server.reserve_ticket(self.sid, ticket["expires_at"])
        rb = secrets.randbelow(2**128 - 1) + 1
        challenge = seal(
            key, {"ra": proof["ra"], "rb": rb}, "CHALLENGE", self.sid, "bob:alice"
        )
        self.server.trace.event("challenge_sent", session_id=self.sid, rb=str(rb))
        send_frame(self.request, challenge)
        response = recv_frame(self.request)
        answer = open_envelope(key, response, "PROOF", "alice:bob", self.sid)
        if (
            response["meta"]["sequence"] != 0
            or response["meta"]["nonce"] == opening_nonce
        ):
            raise Rejected("REPLAY")
        if (
            type(answer.get("rb_minus_one")) is not int
            or answer["rb_minus_one"] != rb - 1
        ):
            raise Rejected("CHALLENGE")
        check_lifetime(ticket, self.server.config.clock_skew)
        received = ReplayWindow((opening_nonce, response["meta"]["nonce"]))
        ack = seal(
            key,
            {"established": True, "ra": proof["ra"]},
            "ESTABLISHED",
            self.sid,
            "bob:alice",
        )
        self.server.trace.event("established", session_id=self.sid)
        send_frame(self.request, ack)
        return received

    def _rpc_loop(self, key: bytes, ticket: dict, received: ReplayWindow) -> None:
        while True:
            request = recv_frame(self.request)
            payload = open_envelope(key, request, "RPC_REQUEST", "alice:bob", self.sid)
            check_lifetime(ticket, self.server.config.clock_skew)
            received.accept(request["meta"])
            result = self.server.store.execute(payload)
            self.server.trace.event(
                "rpc_executed",
                session_id=self.sid,
                sequence=request["meta"]["sequence"],
                nonce=request["meta"]["nonce"],
                op=payload.get("op")
                if payload.get("op") in ("Write", "Read")
                else "invalid",
                revision=result.get("revision"),
                ok=result["ok"],
            )
            send_frame(
                self.request,
                seal(
                    key,
                    {"request_nonce": request["meta"]["nonce"], "result": result},
                    "RPC_RESPONSE",
                    self.sid,
                    "bob:alice",
                    request["meta"]["sequence"],
                ),
            )


def serve(config: Config, managed: bool = False):
    with Service(config) as server:
        if managed:

            def watch_parent():
                # Dong server bang pipe rieng; khong mo lenh STOP khong xac thuc tren mang.
                sys.stdin.readline()
                server.shutdown()

            threading.Thread(target=watch_parent, daemon=True).start()
        server.trace.event("ready", address=list(server.server_address))
        try:
            server.serve_forever(poll_interval=0.05)
        except KeyboardInterrupt:
            pass
        finally:
            server.trace.event("stopped")
