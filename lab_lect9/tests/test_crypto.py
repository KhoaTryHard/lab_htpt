import copy
import secrets
import unittest
from unittest.mock import patch

from secure_rpc_lab.crypto import (
    Rejected,
    aes_decrypt,
    aes_encrypt,
    canonical,
    mac,
    nonce,
    open_envelope,
    parse_json,
    seal,
)
from secure_rpc_lab.scenarios import flip


class CryptoTests(unittest.TestCase):
    def setUp(self):
        self.key = secrets.token_bytes(32)
        self.sid = nonce()

    def test_aes256_cbc_nist_sp800_38a(self):
        # NIST SP 800-38A, F.2.5: AES-256 CBC, khong padding vector.
        key = bytes.fromhex(
            "603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4"
        )
        iv = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
        plain = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")
        cipher = bytes.fromhex("f58c4c04d6e5f1ba779eabfb5f7bfbd6")
        self.assertEqual(aes_encrypt(key, iv, plain), cipher)
        self.assertEqual(aes_decrypt(key, iv, cipher), plain)

    def test_hmac_sha256_rfc4231(self):
        self.assertEqual(
            mac(bytes.fromhex("0b" * 20), b"Hi There").hex(),
            "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7",
        )

    def test_roundtrip_json_padding_boundaries_and_unicode(self):
        for n in (0, 1, 15, 16, 17, 31, 32, 255):
            payload = {"text": "x" * n, "unicode": "Số dư", "value": 500}
            envelope = seal(self.key, payload, "RPC_REQUEST", self.sid, "alice:bob")
            self.assertEqual(
                open_envelope(self.key, envelope, "RPC_REQUEST", "alice:bob", self.sid),
                payload,
            )
            self.assertNotIn("Số dư".encode(), canonical(envelope))

    def test_fresh_iv_changes_ciphertext_for_identical_plaintext(self):
        frames = [
            seal(self.key, {"value": 500}, "RPC_REQUEST", self.sid, "alice:bob")
            for _ in range(20)
        ]
        self.assertEqual(len({x["iv"] for x in frames}), 20)
        self.assertEqual(len({x["ciphertext"] for x in frames}), 20)
        self.assertEqual(len({x["meta"]["nonce"] for x in frames}), 20)

    def test_tampering_is_rejected_before_aes(self):
        frame = seal(self.key, {"value": 500}, "RPC_REQUEST", self.sid, "alice:bob")
        for field in ("meta", "iv", "ciphertext", "hmac"):
            with (
                self.subTest(field=field),
                patch("secure_rpc_lab.crypto.aes_decrypt") as decrypt,
            ):
                with self.assertRaisesRegex(Rejected, "BAD_MAC"):
                    open_envelope(
                        self.key,
                        flip(frame, field),
                        "RPC_REQUEST",
                        "alice:bob",
                        self.sid,
                    )
                decrypt.assert_not_called()

    def test_wrong_key_and_cross_context(self):
        frame = seal(self.key, {}, "RPC_REQUEST", self.sid, "alice:bob")
        with self.assertRaisesRegex(Rejected, "BAD_MAC"):
            open_envelope(
                secrets.token_bytes(32), frame, "RPC_REQUEST", "alice:bob", self.sid
            )
        for kind, direction, sid in (
            ("RPC_RESPONSE", "alice:bob", self.sid),
            ("RPC_REQUEST", "bob:alice", self.sid),
            ("RPC_REQUEST", "alice:bob", nonce()),
        ):
            with self.assertRaisesRegex(Rejected, "CONTEXT"):
                open_envelope(self.key, frame, kind, direction, sid)

    def test_parser_rejects_duplicates_nonfinite_and_invalid_utf8(self):
        for value in (b'{"a":1,"a":2}', b'{"x":NaN}', b'{"x":Infinity}', b"\xff"):
            with self.assertRaises(ValueError):
                parse_json(value)

    def test_envelope_shape_and_nonce_validation(self):
        frame = seal(
            self.key, {}, "RPC_REQUEST", self.sid, "alice:bob", message_nonce="short"
        )
        with self.assertRaisesRegex(Rejected, "CONTEXT"):
            open_envelope(self.key, frame, "RPC_REQUEST", "alice:bob", self.sid)
        invalid = copy.deepcopy(frame)
        invalid["extra"] = 1
        with self.assertRaisesRegex(Rejected, "BAD_ENVELOPE"):
            open_envelope(self.key, invalid, "RPC_REQUEST", "alice:bob", self.sid)
