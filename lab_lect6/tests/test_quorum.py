"""Đối chiếu công thức bằng phép giao tập hợp độc lập."""

import itertools
import subprocess
import sys
import unittest
from copy import deepcopy
from replication_lab.model import Policy, Store, Unavailable


def groups(n, size):
    return [set(g) for g in itertools.combinations(range(1, n + 1), size)]


class QuorumTests(unittest.TestCase):
    def test_all_25_pairs_and_321_intersections(self):
        valid = checked = 0
        for r, w in itertools.product(range(1, 6), repeat=2):
            reads, writes = groups(5, r), groups(5, w)
            with self.subTest(nr=r, nw=w):
                if not (
                    all(a & b for a in reads for b in writes)
                    and all(a & b for a in writes for b in writes)
                ):
                    with self.assertRaises(ValueError):
                        Policy(5, r, w)
                    continue
                valid += 1
                for write_set in writes:
                    db = Store(Policy(5, r, w))
                    newest, acks = db.put("x", "new", write_set)
                    self.assertEqual(set(acks), write_set)
                    for read_set in reads:
                        got, votes = db.get("x", read_set)
                        self.assertEqual(set(votes), read_set)
                        self.assertEqual(got, newest)
                        checked += 1
        self.assertEqual((valid, checked), (12, 321))

    def test_even_odd_and_one(self):
        for n in (1, 2, 3, 4, 6, 7, 8):
            w = n // 2 + 1
            db = Store(Policy(n, n - w + 1, w))
            record, _ = db.put("x", "v")
            self.assertEqual(db.get("x", reversed(db.replicas))[0], record)
            if n > 1:
                with self.assertRaises(ValueError):
                    Policy(n, n, w - 1)

    def test_invalid_parameters(self):
        for args in (
            (0, 1, 1),
            (5, 0, 5),
            (5, 6, 4),
            (5, 4, 6),
            (5, True, 5),
            (5, 2, 4.0),
            (5, 1, -1),
        ):
            with self.assertRaises(ValueError):
                Policy(*args)

    def test_latest_version_and_recovery(self):
        db = Store(Policy(5, 3, 3))
        self.assertIsNone(db.get("unknown")[0])
        db.put("x", "first")
        db.crash(1, 2)
        latest, _ = db.put("x", "second")
        other, _ = db.put("y", "third")
        db.restart(1)
        got, votes = db.get("x", [1, 4, 5])
        self.assertLess(votes[1].version, got.version)
        self.assertEqual(got, latest)
        db.recover(2)
        self.assertEqual(db.replicas[2], {"x": latest, "y": other})

    def test_failure_no_partial_writes(self):
        db = Store(Policy(5, 3, 3))
        db.put("x", "old")
        before = deepcopy(db.replicas)
        db.crash(1, 2, 3)
        for f in (
            lambda: db.put("x", "new"),
            lambda: db.get("x"),
            lambda: db.recover(1),
        ):
            with self.assertRaises(Unavailable):
                f()
        self.assertEqual(db.replicas, before)
        self.assertEqual(db.version, 1)
        self.assertEqual(db.down, {1, 2, 3})

    def test_duplicate_or_invalid_votes(self):
        db = Store(Policy(5, 3, 3))
        for voters in ([1, 1, 2], [1, 2, 6], [1, 2, False]):
            with self.assertRaises(ValueError):
                db.put("x", "bad", voters)
        self.assertEqual(db.version, 0)

    def test_cli(self):
        def run(*args):
            return subprocess.run(
                [sys.executable, "-B", "-m", "replication_lab", *args],
                capture_output=True,
                encoding="utf8",
                timeout=10,
            )

        self.assertIn("PASS 7/7", run().stdout)
        self.assertEqual(run("demo", "--scenario", "all").returncode, 0)
        self.assertEqual(
            run("validate", "--n", "5", "--nr", "2", "--nw", "3").returncode, 2
        )
        self.assertEqual(
            run("validate", "--n", "5", "--nr", "3", "--nw", "3").returncode, 0
        )
        self.assertIn(
            "GET name", run("simulate", "--n", "6", "--nr", "3", "--nw", "4").stdout
        )
