import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from secure_group_lab.client import GroupClient
from secure_group_lab.crypto import b64, new_key
from secure_group_lab.demo import run_demo
from secure_group_lab.harness import Cluster
from secure_group_lab.server import KeyServer


class IntegrationTests(unittest.TestCase):
    def test_slide39_real_processes_and_full_scenarios(self):
        with tempfile.TemporaryDirectory() as directory:
            lines = []
            evidence = run_demo(Path(directory) / "run", lines.append, extended=True)
            self.assertTrue(evidence["passed"], evidence.get("error"))
            self.assertTrue(evidence["cleanup"]["ok"])
            self.assertTrue(evidence["outside_cleanup"]["ok"])
            self.assertEqual(len(set(evidence["pids"].values())), 9)
            self.assertEqual(evidence["checks"]["join"]["block_count"], 3)
            self.assertEqual(evidence["checks"]["leave"]["block_count"], 6)
            self.assertEqual(
                sum("Generated 6 Rekey Blocks" in line for line in lines), 1
            )
            self.assertIn(
                "[ABAC_ENGINE] Policy Evaluation PASSED -> Multicast Delivered.", lines
            )
            expected = [
                "[KEY_SERVER] LKH Binary Tree Initialized (N=8 Members, Height h=3).",
                "[CLIENT_3] Joining Group... LKH Rekey Sent: 3 Encrypted Blocks.",
                "[KEY_SERVER] Multicast Dispatch: AES-256 Payload Encrypted under Root Key K_0.",
                "[CLIENT_7] Leaving Group... Executing Backward Secrecy Rekey.",
                "[KEY_SERVER] Generated 6 Rekey Blocks (d*h = 2*3). Revoked Client_7.",
                "[CLIENT_1] Received Rekey Msg -> Updated Path Keys to Root Key K_0_New.",
                "[ABAC_ENGINE] Policy Evaluation PASSED -> Multicast Delivered.",
            ]
            self.assertEqual([line for line in lines if line in expected], expected)
            for name in ("join", "leave"):
                result = evidence["checks"][name]
                self.assertEqual(result["block_count"], len(result["rekey"]["blocks"]))
            for name in ("abac_role", "abac_action", "abac_time"):
                self.assertTrue(evidence["checks"][name]["no_delivery_verified"])
            self.assertEqual(
                evidence["checks"]["delivery"]["policy"]["time"], "10:00:00"
            )
            self.assertLessEqual(len([line for line in lines if line.strip()]), 24)
            path = Path(directory) / "run"
            saved = (path / "console.txt").read_text(encoding="utf-8")
            self.assertNotIn(str(path.resolve()), saved)
            self.assertTrue((path / "summary.txt").is_file())
            self.assertIn('7/7 client đúng plaintext "Tin sau khi Client_7 rời"', saved)
            self.assertNotIn('ciphertext":', saved)

    def test_cleanup_when_controller_is_interrupted(self):
        with tempfile.TemporaryDirectory() as directory:
            cluster = Cluster(directory, capacity=2)
            with self.assertRaises(KeyboardInterrupt), cluster:
                raise KeyboardInterrupt
            self.assertTrue(cluster.cleanup["ok"])


class FailureTests(unittest.TestCase):
    def setUp(self):
        self.credentials = {str(m): b64(new_key()) for m in (1, 2)}
        self.server = KeyServer(
            {
                "capacity": 2,
                "credentials": self.credentials,
                "roles": {"1": "Publisher", "2": "Publisher"},
                "demo_time": "10:00",
            }
        )
        self.thread = threading.Thread(target=self.server.serve)
        self.thread.start()
        self.clients = []

    def client(self, member, credential=None):
        client = GroupClient(
            {
                "member": member,
                "credential": credential or self.credentials[str(member)],
                "address": self.server.address,
            }
        )
        self.clients.append(client)
        return client

    def tearDown(self):
        for client in self.clients:
            client.close()
        self.server.close()
        self.thread.join(8)

    def test_wrong_bootstrap_key_rejected(self):
        with self.assertRaises((EOFError, ConnectionError, OSError)):
            self.client(1, b64(new_key()))
        self.assertNotIn(1, self.server.peers)

    def test_client_close_is_repeatable_and_stops_reader(self):
        client = self.client(1)
        client.close()
        client.close()
        self.assertFalse(client.reader.is_alive())
        self.assertEqual(client.sock.fileno(), -1)

    def test_server_close_is_repeatable_and_disconnects_clients(self):
        client = self.client(1)
        self.server.close()
        self.server.close()
        self.thread.join(3)
        client.reader.join(3)
        self.assertFalse(self.thread.is_alive())
        self.assertFalse(client.reader.is_alive())

    def test_failed_rekey_ack_prevents_further_dispatch(self):
        first, second = self.client(1), self.client(2)
        with patch.object(
            second.ring, "apply", side_effect=ValueError("test rejection")
        ):
            result = first.request("LEAVE")
        self.assertFalse(result["ok"])
        self.assertFalse(self.server.healthy)
        result = second.request(
            "MULTICAST", action="MULTICAST", payload="must not deliver"
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "KEY_STATE_UNCERTAIN_RESTART_REQUIRED")
        self.assertEqual(second.deliveries, [])

    def test_client_cannot_override_role_time_or_action_policy(self):
        self.server.roles[1] = "Subscriber"
        client = self.client(1)
        result = client.request(
            "MULTICAST",
            action="MULTICAST",
            role="Publisher",
            time="10:00",
            payload="forged attributes",
        )
        self.assertEqual(result["reason"], "ROLE_DENIED")
        self.assertEqual(client.deliveries, [])

    def test_rekey_timeout_prevents_dispatch(self):
        first, second = self.client(1), self.client(2)
        original = second.channel.send

        def drop_ack(message):
            if message.get("type") != "ACK":
                original(message)

        with (
            patch.object(second.channel, "send", side_effect=drop_ack),
            patch("secure_group_lab.server.ACK_TIMEOUT", 0.15),
        ):
            result = first.request("LEAVE")
        self.assertFalse(result["ok"])
        self.assertFalse(self.server.healthy)
        result = second.request("MULTICAST", action="MULTICAST", payload="no dispatch")
        self.assertEqual(result["reason"], "KEY_STATE_UNCERTAIN_RESTART_REQUIRED")
        self.assertEqual(second.deliveries, [])

    def test_incorrect_plaintext_ack_is_not_reported_as_delivered(self):
        first, second = self.client(1), self.client(2)
        original = second.channel.send

        def corrupt_ack(message):
            if message.get("type") == "ACK" and "text" in message:
                message = {**message, "text": "incorrect plaintext"}
            original(message)

        with patch.object(second.channel, "send", side_effect=corrupt_ack):
            result = first.request(
                "MULTICAST", action="MULTICAST", payload="correct plaintext"
            )
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "PLAINTEXT_MISMATCH:2")

    def test_policy_result_uses_server_attributes(self):
        first, _ = self.client(1), self.client(2)
        result = first.request(
            "MULTICAST",
            action="MULTICAST",
            payload="test",
            role="Subscriber",
            time="19:00",
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["policy"]["role"], "Publisher")
        self.assertEqual(result["policy"]["time"], "10:00:00")
        self.assertEqual(result["policy"]["subject"], 1)
