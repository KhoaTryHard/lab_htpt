import concurrent.futures
import socket
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path

from secure_rpc_lab.config import Config, initialize
from secure_rpc_lab.crypto import Rejected, nonce
from secure_rpc_lab.model import ReplayWindow, Store
from secure_rpc_lab.protocol import MAX_FRAME, encode_frame, recv_frame


class StateTests(unittest.TestCase):
    def test_nonce_not_just_sequence_blocks_replay(self):
        window = ReplayWindow()
        used = nonce()
        window.accept({"nonce": used, "sequence": 1})
        with self.assertRaisesRegex(Rejected, "REPLAY"):
            window.accept({"nonce": used, "sequence": 2})
        with self.assertRaisesRegex(Rejected, "SEQUENCE"):
            window.accept({"nonce": nonce(), "sequence": 3})

    def test_simultaneous_duplicate_is_accepted_once(self):
        window = ReplayWindow()
        barrier = threading.Barrier(8)
        message = {"nonce": nonce(), "sequence": 1}

        def attempt(_):
            barrier.wait()
            try:
                window.accept(message)
                return True
            except Rejected:
                return False

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt, range(8))), 1)

    def test_store_null_missing_and_invalid_operation(self):
        store = Store()
        self.assertFalse(store.execute({"op": "Read", "key": "k"})["found"])
        written = store.execute({"op": "Write", "key": "k", "value": None})
        self.assertTrue(written["found"])
        self.assertEqual(written["revision"], 1)
        self.assertEqual(
            store.execute({"op": "Delete", "key": "k"})["error"], "INVALID_OPERATION"
        )
        self.assertEqual(store.execute({"op": "Read", "key": "k"}), written)

    def test_configuration_limits_keys_per_role(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = initialize(Path(tmp))
            self.assertEqual(set(Config.load(paths["Alice"]).keys), {"Alice"})
            self.assertEqual(set(Config.load(paths["Bob"]).keys), {"Bob"})
            self.assertEqual(set(Config.load(paths["KDC"]).keys), {"Alice", "Bob"})
            with self.assertRaises(ValueError):
                Config.load(paths["Alice"], "Bob")
            with self.assertRaises(ValueError):
                initialize(Path(tmp))


class FrameTests(unittest.TestCase):
    def test_frame_has_total_deadline_despite_slow_drip(self):
        left, right = socket.socketpair()
        with left, right:
            left.settimeout(0.15)

            def slow_sender():
                try:
                    for byte in encode_frame({"slow": True}):
                        right.sendall(bytes([byte]))
                        time.sleep(0.07)
                except OSError:
                    pass

            thread = threading.Thread(target=slow_sender)
            thread.start()
            start = time.monotonic()
            with self.assertRaises(TimeoutError):
                recv_frame(left)
            elapsed = time.monotonic() - start
            left.close()
            thread.join(timeout=2)
            self.assertLess(elapsed, 0.4)

    def test_partial_tcp_reads(self):
        left, right = socket.socketpair()
        with left, right:
            left.settimeout(2)
            frame = encode_frame({"hello": "xin chào"})

            def sender():
                for byte in frame:
                    right.sendall(bytes([byte]))

            thread = threading.Thread(target=sender)
            thread.start()
            self.assertEqual(recv_frame(left), {"hello": "xin chào"})
            thread.join()

    def test_truncated_oversized_and_invalid_json(self):
        for data, error in (
            (b"\x00\x00", EOFError),
            (struct.pack("!I", MAX_FRAME + 1), ValueError),
            (struct.pack("!I", 2) + b"xx", ValueError),
            (struct.pack("!I", 2) + b"[]", ValueError),
        ):
            with self.subTest(data=data):
                left, right = socket.socketpair()
                with left, right:
                    left.settimeout(2)
                    right.sendall(data)
                    right.shutdown(socket.SHUT_WR)
                    with self.assertRaises(error):
                        recv_frame(left)
