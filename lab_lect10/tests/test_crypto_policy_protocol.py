import copy
import socket
import struct
import threading
import unittest
from datetime import time

from cryptography.exceptions import InvalidTag

from secure_group_lab.crypto import b64, canonical, new_key, open_sealed, seal, unb64
from secure_group_lab.policy import Policy
from secure_group_lab.protocol import MAX_FRAME, Channel, recv_frame


class CryptoTests(unittest.TestCase):
    def test_roundtrip_and_nonce_uniqueness(self):
        key = new_key()
        envelopes = [
            seal(key, {"text": "Tiếng Việt"}, {"purpose": "TEST"}) for _ in range(100)
        ]
        self.assertEqual(len({e["nonce"] for e in envelopes}), 100)
        self.assertEqual({len(unb64(e["nonce"])) for e in envelopes}, {12})
        self.assertEqual(open_sealed(key, envelopes[0]), {"text": "Tiếng Việt"})

    def test_wrong_key_ciphertext_tag_and_aad_rejected(self):
        key = new_key()
        envelope = seal(key, {"secret": 42}, {"purpose": "MULTICAST", "epoch": 1})
        with self.assertRaises(InvalidTag):
            open_sealed(new_key(), envelope)
        for position in (0, -1):
            bad = copy.deepcopy(envelope)
            raw = bytearray(unb64(bad["ciphertext"]))
            raw[position] ^= 1
            bad["ciphertext"] = b64(raw)
            with self.assertRaises(InvalidTag):
                open_sealed(key, bad)
        bad = copy.deepcopy(envelope)
        bad["meta"]["epoch"] += 1
        with self.assertRaises(InvalidTag):
            open_sealed(key, bad)

    def test_requires_256_bit_key_and_valid_nonce(self):
        with self.assertRaises(ValueError):
            seal(b"a" * 16, {}, {})
        packet = seal(new_key(), {}, {})
        packet["nonce"] = b64(b"short")
        with self.assertRaises(ValueError):
            open_sealed(new_key(), packet)


class PolicyTests(unittest.TestCase):
    def test_inclusive_boundaries(self):
        policy = Policy()
        for when, allowed in (
            (time(7, 59, 59), False),
            (time(8), True),
            (time(18), True),
            (time(18, 0, 1), False),
        ):
            with self.subTest(when=when):
                self.assertEqual(
                    policy.evaluate(True, "Publisher", "MULTICAST", when)[0], allowed
                )

    def test_default_deny_attributes(self):
        policy = Policy("10:00")
        for active, role, action, reason in (
            (False, "Publisher", "MULTICAST", "NOT_MEMBER"),
            (True, "Subscriber", "MULTICAST", "ROLE_DENIED"),
            (True, None, "MULTICAST", "ROLE_DENIED"),
            (True, "publisher", "MULTICAST", "ROLE_DENIED"),
            (True, "Publisher", "WRITE", "ACTION_DENIED"),
            (True, "Publisher", None, "ACTION_DENIED"),
        ):
            with self.subTest(active=active, role=role, action=action):
                self.assertEqual(policy.evaluate(active, role, action), (False, reason))


class ProtocolTests(unittest.TestCase):
    def test_fragmented_and_coalesced_frames(self):
        left, right = socket.socketpair()
        messages = [{"n": 1}, {"n": 2}]
        raw = b"".join(
            struct.pack("!I", len(canonical(m))) + canonical(m) for m in messages
        )

        def sender():
            for byte in raw:
                left.sendall(bytes([byte]))
            left.close()

        thread = threading.Thread(target=sender)
        thread.start()
        try:
            self.assertEqual([recv_frame(right), recv_frame(right)], messages)
        finally:
            right.close()
            thread.join()

    def test_oversize_and_truncated_frames(self):
        for raw, error in (
            (struct.pack("!I", MAX_FRAME + 1), ValueError),
            (struct.pack("!I", 10) + b"{}", EOFError),
        ):
            left, right = socket.socketpair()
            try:
                left.sendall(raw)
                left.shutdown(socket.SHUT_WR)
                with self.assertRaises(error):
                    recv_frame(right)
            finally:
                left.close()
                right.close()

    def test_channel_replay_and_wrong_direction_rejected(self):
        left, right = socket.socketpair()
        key = new_key()
        client = Channel(left, key, 1, "session")
        server = Channel(right, key, 1, "session", server=True)
        try:
            client.send({"type": "HELLO"})
            self.assertEqual(server.receive(), {"type": "HELLO"})
            client.sent = 0
            client.send({"type": "HELLO"})
            with self.assertRaises(ValueError):
                server.receive()
        finally:
            client.close()
            server.close()
