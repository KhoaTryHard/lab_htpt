"""Kiểm chứng vector, log liên tục, chống ghi lặp và chọn giá trị nhất quán."""

import unittest

from session_proxy_lab.model import (
    ZERO,
    Session,
    Store,
    Write,
    dominates,
    merge,
    vector,
)


def item(sequence=1, version=None, origin="S1", value=None, session="alice"):
    return Write(
        origin,
        sequence,
        version or sequence,
        session,
        f"{origin}-{sequence}",
        "profile",
        value if value is not None else f"v{sequence}",
    )


class VectorTests(unittest.TestCase):
    def test_equal_dominates(self):
        self.assertTrue(dominates((1, 2, 0), (1, 2, 0)))

    def test_component_comparison(self):
        self.assertTrue(dominates((5, 3, 0), (4, 2, 0)))
        self.assertFalse(dominates((4, 1, 0), (4, 2, 0)))

    def test_concurrent_is_not_dominance(self):
        self.assertFalse(dominates((2, 0, 1), (2, 2, 0)))
        self.assertFalse(dominates((2, 2, 0), (2, 0, 1)))

    def test_merge_componentwise(self):
        self.assertEqual(merge((2, 0, 1), (2, 2, 0)), (2, 2, 1))

    def test_reject_invalid_vectors(self):
        for value in (
            [],
            [0, 0],
            [0, 0, 0, 0],
            [-1, 0, 0],
            [True, 0, 0],
            [1.0, 0, 0],
            "000",
            None,
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                vector(value)

    def test_required_guarantees(self):
        expected = {"none": ZERO, "mr": (2, 0, 0), "ryw": (0, 3, 0), "both": (2, 3, 0)}
        for mode, required in expected.items():
            with self.subTest(mode=mode):
                self.assertEqual(
                    Session(mode, (2, 0, 0), (0, 3, 0)).required(), required
                )

    def test_sessions_have_independent_state(self):
        first, second = Session(), Session()
        first.v_read = (3, 0, 0)
        self.assertEqual(second.v_read, ZERO)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.store = Store("S2")

    def test_local_write_increments_only_own_component(self):
        result = self.store.write(
            version=1, session="a", request_id="r", key="k", value="v"
        )
        self.assertEqual(self.store.clock, (0, 1, 0))
        self.assertEqual(result.dot, (0, 1, 0))

    def test_missing_predecessor_blocks_clock_and_visibility(self):
        self.store.apply([item(2)])
        self.assertEqual(self.store.clock, ZERO)
        self.assertFalse(self.store.read("profile", ZERO)["found"])
        self.assertFalse(self.store.read("profile", (2, 0, 0))["ready"])
        self.assertEqual(len(self.store.pending), 1)

    def test_gap_fill_drains_pending_in_order(self):
        self.store.apply([item(3), item(2)])
        applied = self.store.apply([item(1)])
        self.assertEqual([w.sequence for w in applied], [1, 2, 3])
        self.assertEqual(self.store.clock, (3, 0, 0))
        self.assertEqual(self.store.records["profile"].value, "v3")

    def test_duplicate_apply_is_idempotent(self):
        self.store.apply([item()])
        self.assertEqual(self.store.apply([item()]), [])
        self.assertEqual(self.store.clock, (1, 0, 0))
        self.assertEqual(len(self.store.log), 1)

    def test_conflicting_dot_rejected(self):
        self.store.apply([item()])
        with self.assertRaises(ValueError):
            self.store.apply([item(value="different")])
        self.assertEqual(self.store.records["profile"].value, "v1")

    def test_conflicting_batch_is_atomic(self):
        with self.assertRaises(ValueError):
            self.store.apply([item(), item(value="different")])
        self.assertEqual(self.store.clock, ZERO)
        self.assertFalse(self.store.pending)

    def test_conflicting_version_rejected(self):
        self.store.apply([item()])
        with self.assertRaises(ValueError):
            self.store.apply([item(origin="S3")])

    def test_duplicate_local_request_does_not_allocate_sequence(self):
        arguments = dict(version=1, session="a", request_id="r", key="k", value="v")
        self.assertEqual(self.store.write(**arguments), self.store.write(**arguments))
        self.assertEqual(self.store.clock, (0, 1, 0))

    def test_request_id_cannot_change_value(self):
        self.store.write(version=1, session="a", request_id="r", key="k", value="v")
        with self.assertRaises(ValueError):
            self.store.write(
                version=1, session="a", request_id="r", key="k", value="changed"
            )

    def test_boolean_does_not_equal_integer_in_duplicate_write(self):
        self.store.apply([item(value=1)])
        with self.assertRaises(ValueError):
            self.store.apply([item(value=True)])

    def test_delayed_older_write_does_not_overwrite_newer_value(self):
        self.store.apply([item(origin="S3", version=2, value="new")])
        self.store.apply([item(version=1, value="old")])
        self.assertEqual(self.store.clock, (1, 0, 1))
        self.assertEqual(self.store.records["profile"].value, "new")

    def test_merge_order_converges_for_different_origins(self):
        writes = [item(version=3), item(origin="S3", version=2)]
        peer = Store("S3")
        self.store.apply(writes)
        peer.apply(list(reversed(writes)))
        self.assertEqual(self.store.records, peer.records)
        self.assertEqual(self.store.clock, peer.clock)

    def test_fetch_batches_keep_origin_order(self):
        self.store.apply([item(3), item(1), item(2)])
        self.assertEqual(
            [w.sequence for w in self.store.missing_since(ZERO, 2)], [1, 2]
        )
        self.assertEqual(
            [w.sequence for w in self.store.missing_since((2, 0, 0), 2)], [3]
        )

    def test_not_ready_read_hides_record(self):
        self.store.apply([item()])
        reply = self.store.read("profile", (2, 0, 0))
        self.assertFalse(reply["ready"])
        self.assertIsNone(reply["record"])

    def test_ready_missing_key_is_successful_absence(self):
        self.store.apply([item()])
        reply = self.store.read("absent", (1, 0, 0))
        self.assertTrue(reply["ready"])
        self.assertFalse(reply["found"])

    def test_write_roundtrip_and_validation(self):
        self.assertEqual(Write.from_dict(item().to_dict()), item())
        for fields in (
            {"sequence": True},
            {"origin": "S9"},
            {"version": 0},
            {"key": ""},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                Write.from_dict({**item().to_dict(), **fields})
