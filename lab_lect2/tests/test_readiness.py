import copy
import tempfile
import unittest
from pathlib import Path

from dht_lab.chord import NodeRef, build_finger_table
from dht_lab.node import Node
from dht_lab.readiness import topology_errors, wait_for_nodes


class TopologyTests(unittest.TestCase):
    def statuses(self):
        refs = [
            NodeRef("a", 10, "127.0.0.1", 7001),
            NodeRef("b", 170, "127.0.0.1", 7002),
        ]
        return [
            {
                "name": ref.name,
                "node_id": ref.node_id,
                "endpoint": {"host": ref.host, "port": ref.port},
                "bits": 8,
                "ready": True,
                "predecessor": refs[1 - i].to_dict(),
                "successor": refs[1 - i].to_dict(),
                "fingers": build_finger_table(ref, refs, 8),
            }
            for i, ref in enumerate(refs)
        ]

    def test_checks_successor_fingers_and_duplicate_ids(self):
        statuses = self.statuses()
        self.assertEqual(topology_errors(statuses), [])
        bad = copy.deepcopy(statuses)
        bad[0]["successor"] = bad[0]["predecessor"] = {"name": "a", "node_id": 10}
        self.assertTrue(any("successor" in error for error in topology_errors(bad)))
        bad = copy.deepcopy(statuses)
        bad[0]["fingers"][0]["start"] = 999
        self.assertTrue(any("finger" in error for error in topology_errors(bad)))
        statuses[1]["node_id"] = 10
        self.assertTrue(
            any("duplicate" in error for error in topology_errors(statuses))
        )


class ReadinessIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_disconnected_singletons_rejected_and_real_ring_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            nodes = []
            try:
                for i in range(2):
                    node = Node(
                        f"ready-{i}",
                        host="127.0.0.1",
                        port=0,
                        storage_dir=Path(directory) / str(i),
                        bits=8,
                    )
                    nodes.append(node)
                    await node.start()
                with self.assertRaises(TimeoutError):
                    await wait_for_nodes([node.self_ref for node in nodes], 0.4, 1)
                await wait_for_nodes([nodes[0].self_ref], 1, 1)
                await nodes[1].stop()
                replacement = Node(
                    "ready-1",
                    host="127.0.0.1",
                    port=0,
                    storage_dir=Path(directory) / "1",
                    bits=8,
                    bootstrap=[nodes[0].self_ref],
                )
                nodes[1] = replacement
                await replacement.start()
                await wait_for_nodes([node.self_ref for node in nodes], 10, 2)
            finally:
                for node in reversed(nodes):
                    await node.stop()

    async def test_absent_seed_retried_until_overall_timeout(self):
        with self.assertRaises(TimeoutError):
            await wait_for_nodes([NodeRef("missing", -1, "127.0.0.1", 1)], 0.2)
