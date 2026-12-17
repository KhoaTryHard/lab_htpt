"""Kiểm thử 4 tiến trình TCP và hành vi quan sát được ở client."""

import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from session_proxy_lab.harness import PROJECT_ROOT, Cluster
from session_proxy_lab.scenarios import SCENARIOS, expect_value, read, setup, write


class ScenarioTests(unittest.TestCase):
    def run_scenario(self, name):
        with tempfile.TemporaryDirectory(prefix="lab7-test-") as directory:
            cluster = Cluster(
                Path(directory),
                replication=name == "background-replication",
                replication_delay=1.0,
                operation_timeout=3.0 if name == "wait-recovery" else 1.5,
            )
            with cluster:
                evidence = SCENARIOS[name](cluster)
                self.assertTrue(evidence)
            self.assertTrue(cluster.cleanup_verified)

    def test_slide38(self):
        self.run_scenario("slide38")

    def test_monotonic_reads(self):
        self.run_scenario("monotonic-reads")

    def test_combined_read_and_write_history(self):
        self.run_scenario("combined")

    def test_stall_until_replication(self):
        self.run_scenario("wait-recovery")

    def test_timeout_preserves_session(self):
        self.run_scenario("timeout")

    def test_fetch_from_alternate_peer(self):
        self.run_scenario("alternate-source")

    def test_sessions_and_delayed_conflicting_write(self):
        self.run_scenario("session-isolation")

    def test_delayed_background_convergence(self):
        self.run_scenario("background-replication")


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="lab7-client-")
        cls.cluster = Cluster(Path(cls.temp.name), batch_size=2)
        try:
            cls.cluster.start_all()
        except BaseException:
            cls.cluster.close()
            cls.temp.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            cls.cluster.close()
            if not cls.cluster.cleanup_verified:
                raise AssertionError("Processes were not cleaned up")
        finally:
            cls.temp.cleanup()

    def test_write_retry_is_idempotent_and_target_is_fixed(self):
        c = self.cluster
        first = write(c, session="retry", key="retry", request_id="retry-id")
        again = write(c, session="retry", key="retry", request_id="retry-id")
        self.assertEqual(first["write"], again["write"])
        self.assertEqual(first["vector"], again["vector"])
        changed = c.call(
            "PROXY",
            "WRITE",
            session="retry",
            server="S2",
            key="retry",
            value="Alice",
            request_id="retry-id",
        )
        self.assertFalse(changed["ok"])
        self.assertEqual(changed["error"]["code"], "REQUEST_ERROR")

    def test_paginated_fetch_eventually_satisfies_history(self):
        c = self.cluster
        for i in range(7):
            write(c, session="batch", key="batch", value=i)
        reply = read(c, "S3", session="batch", key="batch")
        expect_value(reply, 6)
        self.assertGreaterEqual(len(reply["fetched"]), 4)

    def test_reject_invalid_target_and_vector_without_stopping_node(self):
        c = self.cluster
        wrong = c.call("PROXY", "READ", session="invalid", server="S9", key="x")
        self.assertFalse(wrong["ok"])
        wrong = c.call("S1", "CHECK_READ", key="x", required=[True, 0, 0])
        self.assertFalse(wrong["ok"])
        self.assertTrue(c.call("S1", "PING")["ready"])

    def test_existing_session_cannot_change_guarantees(self):
        c = self.cluster
        setup(c, "fixed-mode", "mr")
        changed = c.call("PROXY", "SESSION", session="fixed-mode", guarantees="none")
        self.assertFalse(changed["ok"])
        self.assertEqual(
            c.call("PROXY", "SESSION", session="fixed-mode")["guarantees"], "mr"
        )

    def test_concurrent_same_session_writes_have_unique_versions(self):
        c = self.cluster

        async def exercise():
            return await asyncio.gather(
                *(
                    c.acall(
                        "PROXY",
                        "WRITE",
                        session="parallel",
                        server="S2",
                        key="parallel",
                        value=i,
                    )
                    for i in range(8)
                )
            )

        replies = asyncio.run(exercise())
        self.assertTrue(all(r["ok"] for r in replies))
        versions = [r["write"]["version"] for r in replies]
        self.assertEqual(len(set(versions)), 8)
        newest = max(replies, key=lambda r: r["write"]["version"])["write"]
        reply = read(c, "S3", session="parallel", key="parallel")
        expect_value(reply, newest["value"])

    def test_missing_key_is_successful_read(self):
        reply = read(self.cluster, "S1", session="missing", key="does-not-exist")
        self.assertFalse(reply["found"])
        self.assertIsNone(reply["record"])

    def test_retry_cannot_change_json_value_type(self):
        c = self.cluster
        write(c, session="typed", key="typed", value=1, request_id="typed-id")
        changed = c.call(
            "PROXY",
            "WRITE",
            session="typed",
            server="S1",
            key="typed",
            value=True,
            request_id="typed-id",
        )
        self.assertFalse(changed["ok"])
        self.assertEqual(changed["error"]["code"], "REQUEST_ERROR")

    def test_invalid_large_value_does_not_advance_session(self):
        c = self.cluster
        setup(c, "large")
        reply = c.call(
            "PROXY",
            "WRITE",
            session="large",
            server="S1",
            key="large",
            value="x" * 9000,
        )
        self.assertFalse(reply["ok"])
        self.assertEqual(
            c.call("PROXY", "SESSION", session="large")["V_write"], [0, 0, 0]
        )

    def test_manual_cli_write_read_and_error_exit(self):
        base = [sys.executable, "-E", "-S", "-B", "-m", "session_proxy_lab"]

        def cli(*args):
            return subprocess.run(
                [*base, *args, "--config", str(self.cluster.config_path)],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=10,
            )

        ack = cli(
            "write",
            "--session",
            "cli",
            "--server",
            "S2",
            "--key",
            "cli",
            "--value",
            "Alice",
        )
        self.assertEqual(ack.returncode, 0, ack.stderr + ack.stdout)
        reply = cli("read", "--session", "cli", "--server", "S1", "--key", "cli")
        self.assertEqual(reply.returncode, 0, reply.stderr + reply.stdout)
        self.assertEqual(json.loads(reply.stdout)["record"]["value"], "Alice")
        changed = cli("session", "--session", "cli", "--guarantees", "none")
        self.assertEqual(changed.returncode, 1)


class FailureTests(unittest.TestCase):
    def test_missing_write_sets_and_unavailable_target_preserve_session(self):
        with tempfile.TemporaryDirectory(prefix="lab7-failure-") as directory:
            cluster = Cluster(Path(directory), operation_timeout=0.8, peer_timeout=0.15)
            with cluster:
                write(cluster, session="failure")
                before = cluster.call("PROXY", "SESSION", session="failure")
                cluster.stop("S1")
                failed_fetch = cluster.call(
                    "PROXY", "READ", session="failure", server="S2", key="profile_name"
                )
                self.assertFalse(failed_fetch["ok"])
                self.assertEqual(failed_fetch["error"]["code"], "SESSION_NOT_READY")
                unavailable = cluster.call(
                    "PROXY", "READ", session="failure", server="S1", key="profile_name"
                )
                self.assertFalse(unavailable["ok"])
                self.assertEqual(unavailable["error"]["code"], "REPLICA_UNAVAILABLE")
                unknown = cluster.call(
                    "PROXY",
                    "WRITE",
                    session="failure",
                    server="S1",
                    key="profile_name",
                    value="Bob",
                )
                self.assertFalse(unknown["ok"])
                self.assertEqual(unknown["error"]["code"], "WRITE_UNCONFIRMED")
                after = cluster.call("PROXY", "SESSION", session="failure")
                self.assertEqual(before["V_read"], after["V_read"])
                self.assertEqual(before["V_write"], after["V_write"])
            self.assertTrue(cluster.cleanup_verified)
