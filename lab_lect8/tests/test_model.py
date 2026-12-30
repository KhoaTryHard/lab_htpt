import itertools
import json
import tempfile
import unittest
from pathlib import Path

from gossip_quorum_lab.config import Config
from gossip_quorum_lab.model import REPLICAS, Record, key_text, newest, quorum


class ModelTests(unittest.TestCase):
    def test_all_gifford_policies_have_required_intersections(self):
        valid = []
        for nr, nw in itertools.product(range(1, 6), repeat=2):
            if nr + nw <= 5 or 2 * nw <= 5:
                with self.assertRaises(ValueError):
                    quorum(nr, nw)
                continue
            valid.append(quorum(nr, nw))
            reads = list(map(set, itertools.combinations(REPLICAS, nr)))
            writes = list(map(set, itertools.combinations(REPLICAS, nw)))
            self.assertTrue(all(r & w for r in reads for w in writes))
            self.assertTrue(all(a & b for a in writes for b in writes))
        self.assertEqual(len(valid), 12)

    def test_quorum_rejects_noninteger_and_out_of_range(self):
        for value in (True, False, None, "3", 3.0, 0, -1, 6):
            for nr, nw in ((value, 3), (3, value)):
                with self.subTest(nr=nr, nw=nw), self.assertRaises(ValueError):
                    quorum(nr, nw)

    def test_merge_is_monotonic_and_idempotent(self):
        first, second = Record("old", 1, False), Record("new", 2, False)
        self.assertEqual(newest(None, first), first)
        self.assertEqual(newest(first, second), second)
        self.assertEqual(newest(second, first), second)
        self.assertEqual(newest(second, second), second)

    def test_equal_version_conflict_is_explicit(self):
        with self.assertRaisesRegex(ValueError, "VERSION_CONFLICT"):
            newest(Record("a", 1, False), Record("b", 1, False))

    def test_tombstone_prevents_resurrection_and_new_put_can_recreate(self):
        old, deleted = Record("old", 1, False), Record(None, 2, True)
        self.assertEqual(newest(old, deleted), deleted)
        self.assertEqual(newest(deleted, old), deleted)
        self.assertEqual(
            newest(deleted, Record("new", 3, False)), Record("new", 3, False)
        )

    def test_record_validation_and_wire_roundtrip(self):
        for record in (
            Record("", 1, False),
            Record("Tiếng Việt", 2, False),
            Record(None, 3, True),
        ):
            self.assertEqual(Record.parse(record.wire()), record)
        invalid = [
            (None, 1, False),
            (42, 1, False),
            ("x", 0, False),
            ("x", True, False),
            ("x", 1, 1),
            ("x", 1, True),
            ("x" * 4097, 1, False),
        ]
        for fields in invalid:
            with self.subTest(fields=fields[:2]), self.assertRaises(ValueError):
                Record(*fields)
        with self.assertRaises(ValueError):
            Record.parse({"value": "x"})

    def test_key_byte_limits(self):
        self.assertEqual(key_text("á" * 128), "á" * 128)
        for key in ("", "á" * 129, None, 1):
            with self.assertRaises(ValueError):
                key_text(key)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "config.json"
        self.data = json.loads(
            (Path(__file__).resolve().parents[1] / "config.json").read_text(
                encoding="utf-8"
            )
        )

    def load(self):
        self.path.write_text(json.dumps(self.data), encoding="utf-8")
        return Config.load(self.path)

    def test_default_config_and_relative_output(self):
        result = self.load()
        self.assertEqual((result.nr, result.nw, result.gossip_interval), (3, 3, 2.0))
        self.assertTrue(result.gossip)
        self.assertEqual(
            result.output, self.path.parent.resolve() / "runs/manual/trace"
        )

    def test_invalid_config_values(self):
        for field, value in (
            ("nr", 1),
            ("nw", 2),
            ("gossip", 1),
            ("gossip_interval", 0),
            ("gossip_interval", float("nan")),
            ("batch_size", 0),
            ("batch_size", 33),
            ("peer_timeout", 5),
            ("unknown", True),
        ):
            with self.subTest(field=field, value=value):
                original = dict(self.data)
                self.data[field] = value
                with self.assertRaises((ValueError, TypeError)):
                    self.load()
                self.data = original

    def test_duplicate_endpoint_and_nonlocal_host(self):
        self.data["addresses"]["S1"] = self.data["addresses"]["S2"].copy()
        with self.assertRaises(ValueError):
            self.load()
        self.data["addresses"]["S1"] = {"host": "0.0.0.0", "port": 58181}
        with self.assertRaises(ValueError):
            self.load()
