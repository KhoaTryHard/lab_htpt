import itertools
import json
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from gossip_quorum_lab.harness import PROJECT_ROOT, Cluster
from gossip_quorum_lab.model import REPLICAS
from gossip_quorum_lab.protocol import MAX_FRAME, encode, receive
from gossip_quorum_lab.scenarios import OPTIONS, SCENARIOS


class ScenarioTests(unittest.TestCase):
    def run_case(self, name):
        with tempfile.TemporaryDirectory() as directory:
            cluster = Cluster(Path(directory), **OPTIONS.get(name, {}))
            with cluster:
                SCENARIOS[name](cluster)
            self.assertTrue(cluster.cleanup_verified)

    def test_slide38(self):
        self.run_case("slide38")

    def test_push_pull_multibatch(self):
        self.run_case("push-pull")

    def test_tombstone_rejoin(self):
        self.run_case("tombstone")

    def test_two_crashes_work_three_fail(self):
        self.run_case("availability")

    def test_rowa(self):
        self.run_case("rowa")

    def test_random_background_gossip_every_two_seconds(self):
        self.run_case("background")

    def test_concurrency_and_retry(self):
        self.run_case("retry-order")

    def test_uncertain_write_and_retry(self):
        self.run_case("uncertain-write")


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.cluster = Cluster(Path(cls.temp.name))
        try:
            cls.cluster.__enter__()
        except BaseException:
            cls.temp.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            cls.cluster.close()
        finally:
            cls.temp.cleanup()

    def test_absent_empty_and_unicode(self):
        c = self.cluster
        missing = c.call("PROXY", "GET", key="absent")
        self.assertTrue(missing["ok"])
        self.assertFalse(missing["found"])
        self.assertIsNone(missing["record"])
        for key, value in (("empty", ""), ("họ_tên", "Nguyễn Khoa")):
            self.assertTrue(c.call("PROXY", "PUT", key=key, value=value)["ok"])
            result = c.call("PROXY", "GET", key=key)
            self.assertTrue(result["found"])
            self.assertEqual(result["value"], value)

    def test_read_chooses_latest_in_mixed_subset(self):
        c = self.cluster
        c.call("PROXY", "PUT", key="mixed", value="old", targets=["S1", "S2", "S3"])
        latest = c.call(
            "PROXY", "PUT", key="mixed", value="new", targets=["S3", "S4", "S5"]
        )
        result = c.call("PROXY", "GET", key="mixed", targets=["S1", "S2", "S4"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["record"], latest["record"])
        self.assertEqual(
            len(set(v["version_number"] for v in result["observed"].values())), 2
        )

    def test_invalid_queries_do_not_change_proxy_version(self):
        c = self.cluster
        version = c.call("PROXY", "STATUS")["version"]
        bad = [
            {"key": ""},
            {"key": "k", "value": "x" * 4097},
            {"key": "k", "nr": 1, "nw": 5},
            {"key": "k", "nr": True},
            {"key": "k", "targets": ["S1", "S1", "S2"]},
            {"key": "k", "targets": []},
        ]
        for fields in bad:
            result = c.call("PROXY", "PUT", **{"value": "x", **fields})
            self.assertFalse(result["ok"])
        self.assertEqual(c.call("PROXY", "STATUS")["version"], version)

    def test_apply_requires_vote_and_late_data_cannot_overwrite(self):
        c = self.cluster
        first = c.call(
            "PROXY",
            "PUT",
            key="late",
            value="old",
            request_id="late-old",
            targets=["S1", "S2", "S3"],
        )
        latest = c.call(
            "PROXY", "PUT", key="late", value="new", targets=["S1", "S2", "S3"]
        )
        late = c.call(
            "S1", "APPLY", key="late", write_id="late-old", record=first["record"]
        )
        self.assertFalse(late["ok"])
        self.assertEqual(c.store("S1")["late"], latest["record"])
        no_vote = c.call(
            "S1", "APPLY", key="unvoted", write_id="no-vote", record=first["record"]
        )
        self.assertFalse(no_vote["ok"])
        self.assertNotIn("unvoted", c.store("S1"))

    def test_duplicate_conflicting_merge_and_bidirectional_block(self):
        c = self.cluster
        record = {"value": "x", "version_number": 1, "is_tombstone": False}
        for _ in range(2):
            self.assertTrue(
                c.call("S4", "MERGE", source="S5", records={"merge": record})["ok"]
            )
        conflict = c.call(
            "S4", "MERGE", source="S5", records={"merge": {**record, "value": "y"}}
        )
        self.assertFalse(conflict["ok"])
        self.assertEqual(c.store("S4")["merge"], record)
        c.control("S4", blocked=["S5"])
        try:
            self.assertFalse(c.call("S5", "GOSSIP", peer="S4")["ok"])
            self.assertFalse(c.call("S4", "GOSSIP", peer="S5")["ok"])
        finally:
            c.control("S4", blocked=[])

    def test_read_timeout_and_alternate_responses(self):
        c = self.cluster
        for node in ("S1", "S2", "S3"):
            c.control(node, read_delay=1.0)
        try:
            result = c.call("PROXY", "GET", key="slow", targets=["S1", "S2", "S3"])
            self.assertFalse(result["ok"])
            self.assertEqual(result["error"]["code"], "QUORUM_UNAVAILABLE")
        finally:
            for node in ("S1", "S2", "S3"):
                c.control(node, read_delay=0)
        self.assertTrue(c.call("PROXY", "GET", key="slow")["ok"])

    def test_simultaneous_same_request_id_applies_once(self):
        c = self.cluster
        with ThreadPoolExecutor(max_workers=5) as pool:
            responses = list(
                pool.map(
                    lambda _: c.call(
                        "PROXY",
                        "PUT",
                        key="same-request",
                        value="x",
                        request_id="simultaneous",
                    ),
                    range(5),
                )
            )
        self.assertTrue(all(r["ok"] for r in responses))
        self.assertEqual(len({r["record"]["version_number"] for r in responses}), 1)
        self.assertEqual(sum(bool(r.get("replayed")) for r in responses), 4)

    def test_retry_id_is_global_across_keys(self):
        c = self.cluster
        first = c.call(
            "PROXY", "PUT", key="global-id-a", value="a", request_id="global-id"
        )
        other = c.call(
            "PROXY", "PUT", key="global-id-b", value="a", request_id="global-id"
        )
        self.assertTrue(first["ok"])
        self.assertFalse(other["ok"])
        self.assertEqual(other["error"]["code"], "REQUEST_CONFLICT")

    def test_invalid_frame_disconnect_and_busy_port(self):
        c = self.cluster
        for raw in (
            struct.pack("!I", MAX_FRAME + 1),
            struct.pack("!I", 1) + b"{",
            encode({"op": "PUT", "request_id": "bad-no-key", "value": "x"}),
        ):
            with socket.create_connection(c.config.addresses["S1"], timeout=2) as sock:
                sock.sendall(raw)
                self.assertFalse(receive(sock)["ok"])
        with socket.create_connection(c.config.addresses["S1"], timeout=2) as sock:
            sock.sendall(b"\x00")
        self.assertTrue(c.call("S1", "PING")["ready"])
        result = subprocess.run(
            [
                sys.executable,
                "-E",
                "-S",
                "-B",
                "-m",
                "gossip_quorum_lab",
                "replica",
                "--id",
                "S1",
                "--config",
                str(c.path),
            ],
            cwd=PROJECT_ROOT,
            capture_output=True,
            timeout=8,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(c.call("S1", "PING")["ready"])

    def test_manual_cli_and_error_exit(self):
        def cli(*args):
            return subprocess.run(
                [
                    sys.executable,
                    "-E",
                    "-S",
                    "-B",
                    "-m",
                    "gossip_quorum_lab",
                    *args,
                    "--config",
                    str(self.cluster.path),
                ],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=10,
            )

        put = cli("write", "--key", "cli", "--value", "Bob", "--nr", "3", "--nw", "3")
        self.assertEqual(put.returncode, 0, put.stderr)
        self.assertEqual(json.loads(cli("read", "--key", "cli").stdout)["value"], "Bob")
        self.assertEqual(
            cli("read", "--key", "cli", "--nr", "1", "--nw", "5").returncode, 1
        )
        self.assertEqual(cli("delete", "--key", "cli").returncode, 0)
        self.assertFalse(json.loads(cli("read", "--key", "cli").stdout)["found"])


class AcceptanceTests(unittest.TestCase):
    def test_every_policy_and_321_read_write_subsets_over_tcp(self):
        count = 0
        with tempfile.TemporaryDirectory() as root:
            for nr, nw in itertools.product(range(1, 6), repeat=2):
                if nr + nw <= 5 or 2 * nw <= 5:
                    continue
                cluster = Cluster(Path(root) / f"{nr}-{nw}", nr=nr, nw=nw)
                with cluster:
                    for index, writes in enumerate(
                        itertools.combinations(REPLICAS, nw)
                    ):
                        key = f"subset-{index}"
                        written = cluster.call(
                            "PROXY", "PUT", key=key, value="v", targets=list(writes)
                        )
                        self.assertTrue(written["ok"], written)
                        self.assertEqual(written["acknowledgements"], nw)
                        for reads in itertools.combinations(REPLICAS, nr):
                            result = cluster.call(
                                "PROXY", "GET", key=key, targets=list(reads)
                            )
                            self.assertTrue(result["ok"], result)
                            self.assertEqual(result["record"], written["record"])
                            self.assertEqual(result["acknowledgements"], nr)
                            count += 1
                self.assertTrue(cluster.cleanup_verified)
        self.assertEqual(count, 321)

    def test_interrupt_and_exception_both_cleanup(self):
        with tempfile.TemporaryDirectory() as root:
            for exception in (KeyboardInterrupt, RuntimeError):
                cluster = Cluster(Path(root) / exception.__name__)
                with self.assertRaises(exception), cluster:
                    self.assertEqual(len(cluster.processes), 6)
                    self.assertTrue(
                        all(p.poll() is None for p in cluster.processes.values())
                    )
                    raise exception("injected after six TCP nodes became ready")
                self.assertTrue(cluster.cleanup_verified)
