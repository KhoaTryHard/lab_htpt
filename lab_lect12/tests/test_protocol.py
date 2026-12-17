import json
import socket
import struct
import threading
import unittest

from dfs_lab.protocol import (
    MAX_FRAME,
    LabError,
    decode_data,
    receive_frame,
    rpc,
    send_frame,
)


class ProtocolTests(unittest.TestCase):
    def test_fragmented_header_and_payload(self):
        left, right = socket.socketpair()
        self.addCleanup(left.close)
        self.addCleanup(right.close)
        expected = {"op": "LOOKUP", "path": "/tệp.txt"}
        body = json.dumps(expected, ensure_ascii=False).encode()
        payload = struct.pack("!I", len(body)) + body

        def transmit():
            for byte in payload:
                left.sendall(bytes([byte]))

        thread = threading.Thread(target=transmit)
        thread.start()
        self.assertEqual(receive_frame(right), expected)
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())

    def test_invalid_lengths_json_and_truncated_connection(self):
        frames = [
            struct.pack("!I", 0),
            struct.pack("!I", MAX_FRAME + 1),
            struct.pack("!I", 2) + b"[]",
            struct.pack("!I", 1) + b"{",
            struct.pack("!I", 3) + b"ab",
            struct.pack("!I", 1) + b"\xff",
        ]
        for frame in frames:
            with self.subTest(frame=frame[:12]):
                left, right = socket.socketpair()
                try:
                    left.sendall(frame)
                    left.shutdown(socket.SHUT_WR)
                    with self.assertRaises(LabError) as ctx:
                        receive_frame(right)
                    self.assertEqual(ctx.exception.code, "BAD_FRAME")
                finally:
                    left.close()
                    right.close()

    def test_data_rejects_invalid_base64_and_non_string(self):
        for value in ("@@", None, 123, "a"):
            with self.subTest(value=value), self.assertRaises(LabError) as ctx:
                decode_data(value)
            self.assertEqual(ctx.exception.code, "BAD_REQUEST")

    def test_timeout_and_mismatched_request_id(self):
        for mismatch in (False, True):
            with self.subTest(mismatch=mismatch), socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                received = threading.Event()
                release = threading.Event()

                def peer():
                    with listener.accept()[0] as sock:
                        receive_frame(sock)
                        received.set()
                        if mismatch:
                            send_frame(
                                sock, {"request_id": "wrong", "ok": True, "result": {}}
                            )
                        else:
                            release.wait(timeout=2)

                thread = threading.Thread(target=peer)
                thread.start()
                try:
                    with self.assertRaises(LabError) as ctx:
                        rpc(listener.getsockname(), "READ", timeout=0.2)
                    self.assertEqual(
                        ctx.exception.code,
                        "BAD_RESPONSE" if mismatch else "RPC_TIMEOUT",
                    )
                    self.assertTrue(received.is_set())
                finally:
                    release.set()
                    thread.join(timeout=2)
                self.assertFalse(thread.is_alive())
