import copy
import secrets
import socket
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from secure_rpc_lab.client import Client, UncertainWrite
from secure_rpc_lab.config import Config
from secure_rpc_lab.crypto import Rejected, nonce, open_envelope, seal
from secure_rpc_lab.harness import Cluster
from secure_rpc_lab.protocol import MAX_FRAME, recv_frame, request, send_frame
from secure_rpc_lab.scenarios import SCENARIOS, expect_closed, flip


class TCPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.cluster = Cluster(Path(cls.temp.name) / "cluster", timeout=1.5)
        try:
            cls.cluster.__enter__()
        except BaseException:
            cls.temp.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            cls.cluster.close()
            assert cls.cluster.cleanup_verified
        finally:
            cls.temp.cleanup()

    def reject_open(self, opening, reason):
        offset = len(self.cluster.events())
        with socket.create_connection(self.cluster.config.addresses["Bob"], 2) as sock:
            send_frame(sock, opening)
            expect_closed(sock)
        return self.cluster.rejection(reason, offset)

    def test_three_processes_and_rubric_scenarios(self):
        self.assertEqual(len(set(self.cluster.startup["process_ids"].values())), 3)
        self.assertEqual(set(self.cluster.startup["ready"]), {"KDC", "Bob"})
        for name, scenario in SCENARIOS.items():
            with self.subTest(scenario=name):
                self.assertTrue(scenario(self.cluster, lambda line: None))

    def test_wrong_alice_key(self):
        config = copy.deepcopy(self.cluster.config)
        config.keys["Alice"] = secrets.token_bytes(32)
        with self.assertRaisesRegex(Rejected, "BAD_MAC"):
            Client(config).grant()

    def test_kdc_reply_checks_nonce_and_identity(self):
        for field, value, reason in (
            ("nonce", nonce(), "KDC_NONCE"),
            ("server", "Eve", "IDENTITY"),
        ):
            client = self.cluster.client()
            client.ra = nonce()
            reply = request(
                client.config.addresses["KDC"],
                {
                    "type": "KDC_REQUEST",
                    "client": "Alice",
                    "server": "Bob",
                    "nonce": client.ra,
                },
            )
            payload = open_envelope(
                client.config.keys["Alice"], reply, "KDC_REPLY", "kdc:alice"
            )
            payload[field] = value
            changed = seal(
                client.config.keys["Alice"],
                payload,
                "KDC_REPLY",
                payload["session_id"],
                "kdc:alice",
            )
            with self.subTest(field=field), self.assertRaisesRegex(Rejected, reason):
                client.accept_grant(changed)

    def test_unknown_principal_rejected_by_kdc(self):
        with socket.create_connection(self.cluster.config.addresses["KDC"], 2) as sock:
            send_frame(
                sock,
                {
                    "type": "KDC_REQUEST",
                    "client": "Eve",
                    "server": "Bob",
                    "nonce": nonce(),
                },
            )
            expect_closed(sock)
        self.assertTrue(
            any(e.get("reason") == "KDC_REQUEST" for e in self.cluster.events("KDC"))
        )

    def test_tampered_ticket(self):
        client = self.cluster.client()
        client.grant()
        opening = client.opening()
        opening["ticket"] = flip(opening["ticket"], "ciphertext")
        self.reject_open(opening, "BAD_MAC")

    def test_wrong_bob_long_term_key(self):
        client = self.cluster.client()
        client.grant()
        bob_key = Config.load(self.cluster.paths["Bob"]).keys["Bob"]
        payload = open_envelope(bob_key, client.ticket, "TICKET", "kdc:bob")
        client.ticket = seal(
            secrets.token_bytes(32), payload, "TICKET", client.sid, "kdc:bob"
        )
        self.reject_open(client.opening(), "BAD_MAC")

    def test_rpc_before_handshake(self):
        self.reject_open({"type": "RPC_REQUEST"}, "HANDSHAKE_REQUIRED")

    def test_ticket_reuse_after_established_and_connection_closed(self):
        with self.cluster.client() as client:
            opening = client.opening()
            self.reject_open(opening, "TICKET_REPLAY")
        self.reject_open(opening, "TICKET_REPLAY")

    def test_challenge_binds_to_alice_nonce(self):
        client = self.cluster.client()
        client.grant()
        envelope = seal(
            client.key, {"ra": nonce(), "rb": 100}, "CHALLENGE", client.sid, "bob:alice"
        )
        with self.assertRaisesRegex(Rejected, "CHALLENGE"):
            client.answer_challenge(envelope)

    def test_old_proof_cannot_answer_new_challenge(self):
        old_client = self.cluster.client()
        old_client.grant()
        with socket.create_connection(old_client.config.addresses["Bob"], 2) as first:
            send_frame(first, old_client.opening())
            old_answer = old_client.answer_challenge(recv_frame(first))
        new_client = self.cluster.client()
        new_client.grant()
        offset = len(self.cluster.events())
        with socket.create_connection(new_client.config.addresses["Bob"], 2) as second:
            send_frame(second, new_client.opening())
            recv_frame(second)
            send_frame(second, old_answer)
            expect_closed(second)
        self.cluster.rejection("BAD_MAC", offset)

    def test_tampered_request_each_authenticated_field(self):
        for field in ("meta", "iv", "ciphertext", "hmac"):
            with self.subTest(field=field), self.cluster.client() as client:
                key = "tamper-" + field
                before = self.cluster.read(key)
                offset = len(self.cluster.events())
                send_frame(client.sock, flip(client.prepare("Write", key, 999), field))
                expect_closed(client.sock)
                self.cluster.rejection("BAD_MAC", offset)
                self.assertEqual(self.cluster.read(key), before)

    def test_tampered_response_each_authenticated_field(self):
        with self.cluster.client() as client:
            client.rpc("Read", "Balance")
            for field in ("meta", "iv", "ciphertext", "hmac"):
                with (
                    self.subTest(field=field),
                    self.assertRaisesRegex(Rejected, "BAD_MAC"),
                ):
                    client.accept_response(
                        flip(client.last_response, field), client.last_request
                    )

    def test_response_replay_and_request_binding(self):
        with self.cluster.client() as client:
            client.rpc("Read", "Balance")
            with self.assertRaisesRegex(Rejected, "REPLAY"):
                client.accept_response(client.last_response, client.last_request)
            with self.assertRaisesRegex(Rejected, "RESPONSE_BINDING"):
                client.accept_response(
                    client.last_response, client.prepare("Read", "Balance")
                )

    def test_reused_nonce_with_valid_mac_and_fresh_sequence(self):
        with self.cluster.client() as client:
            client.rpc("Write", "nonce-test", 500)
            before = self.cluster.read("nonce-test")
            offset = len(self.cluster.events())
            packet = client.prepare(
                "Write",
                "nonce-test",
                999,
                message_nonce=client.last_request["meta"]["nonce"],
            )
            send_frame(client.sock, packet)
            expect_closed(client.sock)
            self.cluster.rejection("REPLAY", offset)
            self.assertEqual(self.cluster.read("nonce-test"), before)

    def test_out_of_order_valid_mac(self):
        with self.cluster.client() as client:
            offset = len(self.cluster.events())
            send_frame(
                client.sock, client.prepare("Write", "out-of-order", 1, sequence=2)
            )
            expect_closed(client.sock)
            self.cluster.rejection("SEQUENCE", offset)
            self.assertFalse(self.cluster.read("out-of-order")["found"])

    def test_wrong_session_and_reflection_valid_mac(self):
        for sid, kind, direction in (
            (nonce(), "RPC_REQUEST", "alice:bob"),
            (None, "RPC_RESPONSE", "bob:alice"),
        ):
            with self.cluster.client() as client:
                offset = len(self.cluster.events())
                packet = seal(
                    client.key,
                    {"op": "Write", "key": "context", "value": 9},
                    kind,
                    sid or client.sid,
                    direction,
                    1,
                )
                send_frame(client.sock, packet)
                expect_closed(client.sock)
                self.cluster.rejection("CONTEXT", offset)
        self.assertFalse(self.cluster.read("context")["found"])

    def test_packet_from_old_session_rejected(self):
        with self.cluster.client() as old:
            old.rpc("Read", "Balance")
            packet = old.last_request
        with self.cluster.client() as current:
            offset = len(self.cluster.events())
            send_frame(current.sock, packet)
            expect_closed(current.sock)
            self.cluster.rejection("BAD_MAC", offset)

    def test_concurrent_duplicate_frames_only_one_write(self):
        key = "concurrent-duplicate"
        with self.cluster.client() as client:
            packet = client.prepare("Write", key, 500)
            barrier = threading.Barrier(2)
            errors = []

            def sender():
                try:
                    barrier.wait()
                    send_frame(client.sock, packet)
                except OSError as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=sender) for _ in range(2)]
            offset = len(self.cluster.events())
            for thread in threads:
                thread.start()
            response = recv_frame(client.sock)
            accepted = client.accept_response(response, packet)
            for thread in threads:
                thread.join()
            self.assertEqual(errors, [])
            expect_closed(client.sock)
            self.cluster.rejection("REPLAY", offset)
        self.assertEqual(self.cluster.read(key), accepted)

    def test_encrypted_application_errors_do_not_change_store(self):
        with self.cluster.client() as client:
            written = client.rpc("Write", "error-test", 500)
            for operation, key, value, expected in (
                ("Delete", "error-test", None, "INVALID_OPERATION"),
                ("Write", "", 1, "INVALID_KEY"),
                ("Write", "error-test", "x" * 9000, "INVALID_VALUE"),
            ):
                result = client.rpc(operation, key, value)
                self.assertEqual(result, {"ok": False, "error": expected})
                self.assertIn("hmac", client.last_response)
            self.assertEqual(client.rpc("Read", "error-test"), written)

    def test_malformed_frames_and_interrupted_handshake_recover(self):
        for frame, reason in (
            (struct.pack("!I", MAX_FRAME + 1), "BAD_FRAME"),
            (struct.pack("!I", 0), "BAD_FRAME"),
            (struct.pack("!I", 2) + b"xx", "BAD_FRAME"),
            (b"\x00", "TIMEOUT"),
        ):
            offset = len(self.cluster.events())
            with socket.create_connection(
                self.cluster.config.addresses["Bob"], 3
            ) as sock:
                sock.sendall(frame)
                expect_closed(sock)
            self.cluster.rejection(reason, offset)
        client = self.cluster.client()
        client.grant()
        with socket.create_connection(client.config.addresses["Bob"], 2) as sock:
            send_frame(sock, client.opening())
            recv_frame(sock)
        self.assertTrue(self.cluster.read("Balance")["ok"])

    def test_lost_write_response_is_uncertain_and_never_auto_retried(self):
        import secure_rpc_lab.client as client_module

        real_receive = client_module.recv_frame
        with self.cluster.client() as client:
            observed = []

            def lose_response(sock):
                observed.append(real_receive(sock))
                raise EOFError("injected response loss after Bob executed")

            with patch("secure_rpc_lab.client.recv_frame", side_effect=lose_response):
                with self.assertRaisesRegex(UncertainWrite, "WRITE_UNCERTAIN"):
                    client.rpc("Write", "lost-response", 500)
            self.assertEqual(len(observed), 1)
            payload = open_envelope(
                client.key, observed[0], "RPC_RESPONSE", "bob:alice", client.sid
            )
        self.assertEqual(self.cluster.read("lost-response"), payload["result"])

    def test_log_files_do_not_contain_keys(self):
        keys = Config.load(self.cluster.paths["KDC"]).keys.values()
        from secure_rpc_lab.crypto import b64

        for path in self.cluster.directory.rglob("*.jsonl"):
            data = path.read_bytes()
            for key in keys:
                self.assertNotIn(b64(key).encode(), data)
                self.assertNotIn(key.hex().encode(), data)


class LifetimeTests(unittest.TestCase):
    def test_expired_active_session_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            with Cluster(
                Path(root) / "expiry", ticket_ttl=1.2, clock_skew=0
            ) as cluster:
                with cluster.client() as client:
                    client.rpc("Write", "expiry", 500)
                    offset = len(cluster.events())
                    time.sleep(1.25)
                    send_frame(client.sock, client.prepare("Write", "expiry", 999))
                    expect_closed(client.sock)
                    cluster.rejection("EXPIRED", offset)
                self.assertEqual(cluster.read("expiry")["value"], 500)
            self.assertTrue(cluster.cleanup_verified)
