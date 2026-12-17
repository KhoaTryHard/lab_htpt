"""TCP framing và kênh bootstrap AES-GCM có sequence chống phát lại."""

import json
import signal
import socket
import struct
import threading

from .crypto import canonical, open_sealed, seal

MAX_FRAME = 2 * 1024 * 1024


def ignore_controller_signals():
    # Controller nhận Ctrl+C và đóng worker theo giao thức, tránh worker chết giữa rekey.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.SIG_IGN)


def exact(sock, count):
    data = bytearray()
    while len(data) < count:
        part = sock.recv(count - len(data))
        if not part:
            raise EOFError("TCP connection closed")
        data.extend(part)
    return bytes(data)


def send_frame(sock, value):
    data = canonical(value)
    if len(data) > MAX_FRAME:
        raise ValueError("FRAME_TOO_LARGE")
    sock.sendall(struct.pack("!I", len(data)) + data)


def recv_frame(sock):
    size = struct.unpack("!I", exact(sock, 4))[0]
    if not 0 < size <= MAX_FRAME:
        raise ValueError("INVALID_FRAME_SIZE")
    value = json.loads(exact(sock, size))
    if not isinstance(value, dict):
        raise ValueError("FRAME_MUST_BE_OBJECT")
    return value


class Channel:
    def __init__(self, sock, key, member, session, server=False):
        self.sock, self.key, self.member, self.session = sock, key, member, session
        self.out_direction = "S2C" if server else "C2S"
        self.in_direction = "C2S" if server else "S2C"
        self.sent = self.received = 0
        self.lock = threading.Lock()

    def meta(self, direction, sequence):
        return {
            "purpose": "CHANNEL",
            "member": self.member,
            "session": self.session,
            "direction": direction,
            "sequence": sequence,
        }

    def send(self, value):
        with self.lock:
            send_frame(
                self.sock,
                seal(self.key, value, self.meta(self.out_direction, self.sent)),
            )
            self.sent += 1

    def receive(self):
        value = open_sealed(
            self.key, recv_frame(self.sock), self.meta(self.in_direction, self.received)
        )
        self.received += 1
        return value

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()
