import socket
import struct
import threading
import unittest

from gossip_quorum_lab.protocol import MAX_FRAME, ProtocolError, encode, receive


class ProtocolTests(unittest.TestCase):
    def exchange(self, raw):
        left, right = socket.socketpair()
        self.addCleanup(left.close)
        self.addCleanup(right.close)
        right.settimeout(0.5)
        left.sendall(raw)
        left.shutdown(socket.SHUT_WR)
        return receive(right)

    def test_unicode_and_nested_roundtrip(self):
        data = {"key": "họ_tên", "value": "Nguyễn Khoa", "nested": {"ok": True}}
        self.assertEqual(self.exchange(encode(data)), data)

    def test_fragmented_frame_is_reassembled(self):
        left, right = socket.socketpair()
        self.addCleanup(left.close)
        self.addCleanup(right.close)
        data = {"request_id": "split", "value": "abc"}
        raw = encode(data)

        def send():
            for byte in raw:
                left.sendall(bytes([byte]))

        worker = threading.Thread(target=send)
        worker.start()
        self.assertEqual(receive(right), data)
        worker.join(timeout=1)
        self.assertFalse(worker.is_alive())

    def test_invalid_lengths(self):
        for length in (0, MAX_FRAME + 1, 2**32 - 1):
            with self.subTest(length=length), self.assertRaises(ProtocolError):
                self.exchange(struct.pack("!I", length))

    def test_truncated_header_and_body(self):
        for raw in (b"\x00", struct.pack("!I", 10) + b"{}"):
            with self.assertRaises(ProtocolError):
                self.exchange(raw)

    def test_bad_json_duplicate_fields_and_nonobjects(self):
        for body in (
            b"{",
            b"[]",
            b"\xff",
            b'{"x":1,"x":2}',
            b'{"x":NaN}',
            b'{"x":Infinity}',
            b'{"x":1e999}',
        ):
            with self.subTest(body=body), self.assertRaises(ProtocolError):
                self.exchange(struct.pack("!I", len(body)) + body)

    def test_encode_rejects_oversize_and_nonfinite(self):
        for value in (float("nan"), float("inf"), "x" * MAX_FRAME, {1, 2}):
            with self.assertRaises(ProtocolError):
                encode({"value": value})
