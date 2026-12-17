"""Alice chi biet K_A; kiem tra Bob va response truoc khi bao thanh cong."""

import socket

from .config import Config
from .crypto import Rejected, nonce, open_envelope, seal, unb64, valid_nonce
from .model import ReplayWindow
from .protocol import recv_frame, request, send_frame
from .services import check_lifetime
from .trace import Trace


class UncertainWrite(RuntimeError):
    """Da gui WRITE nhung chua nhan duoc xac nhan co xac thuc."""


class Client:
    def __init__(self, config: Config, emit=None):
        self.config = config
        self.trace = Trace(config.output, "Alice")
        self.emit = emit or (lambda line: None)
        self.sock = None
        self.key = None
        self.sid = None
        self.sequence = 1
        self.received = ReplayWindow()
        self.last_request = None
        self.last_response = None

    def grant(self):
        self.ra = nonce()
        self.emit(
            f"[CLIENT] Requesting Session Key for Server_Bob from KDC (Nonce R_A = {self.ra})..."
        )
        envelope = request(
            self.config.addresses["KDC"],
            {
                "type": "KDC_REQUEST",
                "client": "Alice",
                "server": "Bob",
                "nonce": self.ra,
            },
            self.config.timeout,
        )
        return self.accept_grant(envelope)

    def accept_grant(self, envelope):
        payload = open_envelope(
            self.config.keys["Alice"], envelope, "KDC_REPLY", "kdc:alice"
        )
        if payload.get("nonce") != self.ra:
            raise Rejected("KDC_NONCE")
        if payload.get("server") != "Bob" or payload.get("client") != "Alice":
            raise Rejected("IDENTITY")
        if payload.get("session_id") != envelope["meta"]["session_id"]:
            raise Rejected("CONTEXT")
        if (
            not valid_nonce(payload.get("session_id"))
            or envelope["meta"]["sequence"] != 0
        ):
            raise Rejected("CONTEXT")
        check_lifetime(payload, self.config.clock_skew)
        self.key = unb64(payload["session_key"])
        if len(self.key) != 32:
            raise Rejected("BAD_TICKET")
        self.sid = payload["session_id"]
        self.ticket = payload["ticket"]
        self.emit("[KDC] Ticket_Bob Generated | Session Key K_AB Created.")
        self.trace.event("grant_verified", session_id=self.sid, ra=self.ra)
        return payload

    def connect(self):
        try:
            self.grant()
            self.sock = socket.create_connection(
                self.config.addresses["Bob"], self.config.timeout
            )
            opening = self.opening()
            self.emit(
                "[CLIENT] Decrypted Response | Ticket_Bob Forwarded to Server_Bob."
            )
            send_frame(self.sock, opening)
            challenge = recv_frame(self.sock)
            proof = self.answer_challenge(challenge)
            send_frame(self.sock, proof)
            ack = recv_frame(self.sock)
            payload = open_envelope(self.key, ack, "ESTABLISHED", "bob:alice", self.sid)
            if (
                payload.get("established") is not True
                or payload.get("ra") != self.ra
                or ack["meta"]["sequence"] != 0
            ):
                raise Rejected("CHALLENGE")
            if ack["meta"]["nonce"] == challenge["meta"]["nonce"]:
                raise Rejected("REPLAY")
            self.received = ReplayWindow(
                (challenge["meta"]["nonce"], ack["meta"]["nonce"])
            )
            self.sequence = 1
            self.trace.event("established", session_id=self.sid)
            self.emit(
                f"[SERVER] Ticket_Bob Decrypted | Nonce Challenge R_B = {self.rb} Verified."
            )
            self.emit("[CLIENT] Secure Channel Established with Server_Bob!")
            return self
        except BaseException:
            self.close()
            raise

    def opening(self):
        return {
            "type": "OPEN",
            "ticket": self.ticket,
            "proof": seal(
                self.key,
                {"client": "Alice", "server": "Bob", "ra": self.ra},
                "OPEN_PROOF",
                self.sid,
                "alice:bob",
            ),
        }

    def answer_challenge(self, envelope):
        challenge = open_envelope(
            self.key, envelope, "CHALLENGE", "bob:alice", self.sid
        )
        self.rb = challenge.get("rb")
        if (
            challenge.get("ra") != self.ra
            or type(self.rb) is not int
            or not 0 < self.rb < 2**128
            or envelope["meta"]["sequence"] != 0
        ):
            raise Rejected("CHALLENGE")
        return seal(
            self.key, {"rb_minus_one": self.rb - 1}, "PROOF", self.sid, "alice:bob"
        )

    def prepare(self, operation: str, key: str, value=None, **overrides):
        payload = {"op": operation, "key": key}
        if operation == "Write":
            payload["value"] = value
        return seal(
            self.key,
            payload,
            "RPC_REQUEST",
            self.sid,
            "alice:bob",
            **{"sequence": self.sequence, **overrides},
        )

    def accept_response(self, envelope, sent):
        payload = open_envelope(
            self.key, envelope, "RPC_RESPONSE", "bob:alice", self.sid
        )
        if payload.get("request_nonce") != sent["meta"]["nonce"]:
            raise Rejected("RESPONSE_BINDING")
        if not isinstance(payload.get("result"), dict):
            raise Rejected("BAD_PAYLOAD")
        self.received.accept(envelope["meta"])
        return payload["result"]

    def exchange(self, envelope):
        if self.sock is None:
            raise RuntimeError("establish the channel first")
        self.last_request = envelope
        send_frame(self.sock, envelope)
        self.last_response = recv_frame(self.sock)
        result = self.accept_response(self.last_response, envelope)
        self.sequence += 1
        return result

    def rpc(self, operation: str, key: str, value=None):
        if operation == "Write":
            self.emit(
                f"[CLIENT] Executing Secure RPC: Write('{key}', {value}) | Encrypted Payload + HMAC Sent."
            )
        try:
            result = self.exchange(self.prepare(operation, key, value))
        except (OSError, EOFError, Rejected) as exc:
            self.close()
            if operation == "Write":
                raise UncertainWrite(
                    "WRITE_UNCERTAIN: chua co ACK hop le; doc kiem tra bang phien moi, khong tu retry"
                ) from exc
            raise
        if result.get("ok"):
            self.emit("[SERVER] HMAC Verified OK | Decrypted RPC Execution Successful.")
        return result

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock = None

    def __enter__(self):
        return self.connect()

    def __exit__(self, *args):
        self.close()
