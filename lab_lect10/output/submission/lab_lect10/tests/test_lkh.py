import copy
import random
import unittest

from cryptography.exceptions import InvalidTag

from secure_group_lab.crypto import open_sealed, seal
from secure_group_lab.lkh import KeyRing, KeyTree, ancestors


class LKHTests(unittest.TestCase):
    def test_initial_tree_and_invalid_capacity(self):
        tree = KeyTree()
        self.assertEqual(tree.height, 3)
        self.assertEqual(len(tree.keys), 15)
        for member in tree.members:
            records = tree.holdings(member)
            self.assertEqual(len(records), 4)
            leaf = tree.members[member]
            self.assertEqual({r["Node_ID"] for r in records}, {leaf, *ancestors(leaf)})
        for n in (0, 1, 3, 7):
            with self.assertRaises(ValueError):
                KeyTree(n)

    def test_every_departure_blocks_and_excludes_departing_keys(self):
        for member in range(1, 9):
            with self.subTest(member=member):
                tree = KeyTree()
                rings = {m: KeyRing(tree.holdings(m)) for m in tree.members}
                old = copy.deepcopy(rings[member])
                plan = tree.leave(member)
                self.assertEqual(len(plan.blocks), 6)
                self.assertEqual(len(plan.changed_nodes), 4)
                self.assertEqual(old.apply(plan.message()), 0)
                envelope = seal(
                    tree.keys[0][1], {"text": "future"}, {"purpose": "MULTICAST"}
                )
                with self.assertRaises(InvalidTag):
                    open_sealed(old.current()[1], envelope)
                for m in tree.members:
                    rings[m].apply(plan.message())
                    rings[m].prune()
                    self.assertEqual(rings[m].current()[1], tree.keys[0][1])
                    self.assertEqual(len(rings[m].keys), 4)

    def test_join_three_encrypted_arrays_and_past_secrecy(self):
        tree = KeyTree(active=[1, 2, 4, 5, 6, 7, 8])
        rings = {m: KeyRing(tree.holdings(m)) for m in tree.members}
        envelope = seal(tree.keys[0][1], {"text": "past"}, {})
        plan = tree.join(3)
        self.assertEqual(len(plan.blocks), 3)
        self.assertEqual(
            sorted(
                len(
                    open_sealed(
                        rings[m].keys[
                            (b["meta"]["wrapping_node"], b["meta"]["wrapping_version"])
                        ],
                        b,
                    )
                )
                for b, m in zip(plan.blocks, (4, 1, 5), strict=True)
            ),
            [1, 2, 3],
        )
        for ring in rings.values():
            ring.apply(plan.message())
            ring.prune()
            self.assertEqual(ring.current()[1], tree.keys[0][1])
            self.assertEqual(len(ring.keys), 4)
        joiner = KeyRing(tree.holdings(3))
        with self.assertRaises(InvalidTag):
            open_sealed(joiner.current()[1], envelope)

    def test_measured_complexity(self):
        for n in (8, 16, 32, 64):
            tree = KeyTree(n)
            left = tree.leave(3)
            joined = tree.join(3)
            self.assertEqual(len(left.blocks), 2 * tree.height)
            self.assertEqual(len(joined.blocks), tree.height)

    def test_sparse_and_repeated_membership_changes(self):
        rng = random.Random(42)
        tree = KeyTree()
        rings = {m: KeyRing(tree.holdings(m)) for m in tree.members}
        # Bao gồm nhóm rỗng, nhóm một người và nhiều chu kỳ tái tham gia.
        operations = [("leave", m) for m in range(1, 9)]
        operations += [("join", m) for m in (8, 1, 3, 6, 2, 4, 5, 7)]
        active = set(range(1, 9))
        for _ in range(40):
            member = rng.randrange(1, 9)
            kind = "leave" if member in active else "join"
            operations.append((kind, member))
            active.symmetric_difference_update({member})
        for kind, member in operations:
            old = copy.deepcopy(rings.get(member))
            if kind == "leave":
                plan = tree.leave(member)
                rings.pop(member)
                self.assertEqual(old.apply(plan.message()), 0)
            else:
                plan = tree.join(member)
            for ring in rings.values():
                ring.apply(plan.message())
                ring.prune()
                self.assertEqual(ring.current()[1], tree.keys[0][1])
            if kind == "join":
                rings[member] = KeyRing(tree.holdings(member))

    def test_invalid_operations_do_not_change_epoch(self):
        tree = KeyTree()
        with self.assertRaisesRegex(ValueError, "ALREADY_MEMBER"):
            tree.join(1)
        with self.assertRaisesRegex(ValueError, "TREE_FULL"):
            tree.join(9)
        self.assertEqual(tree.epoch, 0)
        tree.leave(3)
        with self.assertRaisesRegex(ValueError, "NOT_MEMBER"):
            tree.leave(3)
        with self.assertRaisesRegex(ValueError, "UNKNOWN_MEMBER"):
            tree.join(9)
        self.assertEqual(tree.epoch, 1)
