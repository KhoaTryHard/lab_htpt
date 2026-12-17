import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from pydantic import ValidationError

from order_service_lab.domain import OrderError, OrderStore, OrderWrite

BODY = {
    "customer": "Nguyễn Văn An",
    "items": [{"name": "Sách", "quantity": 2, "unit_price": 123000}],
}


class DomainTests(unittest.TestCase):
    def setUp(self):
        self.store = OrderStore()
        self.body = OrderWrite(**deepcopy(BODY))

    def state(self, status):
        order = self.store.create(self.body)
        for action in {
            "CREATED": [],
            "PAID": ["pay"],
            "CANCELLED": ["cancel"],
            "SHIPPED": ["pay", "ship"],
        }[status]:
            order = self.store.transition(order["id"], action)
        return order

    def test_total_and_server_fields(self):
        order = self.store.create(self.body)
        self.assertEqual(
            (order["id"], order["status"], order["total"]), (1, "CREATED", 246000)
        )
        self.assertEqual(self.store.create(self.body)["id"], 2)

    def test_input_validation_strict_types_and_bounds(self):
        cases = [
            {},
            {"customer": " ", "items": BODY["items"]},
            {**BODY, "items": []},
            {**BODY, "status": "PAID"},
            {**BODY, "id": 102},
            {**BODY, "total": 1},
            {**BODY, "customer": 12},
            {**BODY, "customer": "a" * 121},
        ]
        for field, value in [
            ("name", " "),
            ("quantity", 0),
            ("quantity", -1),
            ("quantity", True),
            ("quantity", "2"),
            ("quantity", 1.5),
            ("quantity", 1001),
            ("unit_price", 0),
            ("unit_price", 1.1),
            ("unit_price", 1_000_000_000_001),
        ]:
            item = {**BODY["items"][0], field: value}
            cases.append({**BODY, "items": [item]})
        for body in cases:
            with self.subTest(body=body), self.assertRaises(ValidationError):
                OrderWrite(**body)

    def test_trim_and_maximum_values(self):
        body = OrderWrite(
            customer="  An  ",
            items=[
                {"name": " Sách ", "quantity": 1000, "unit_price": 1_000_000_000_000}
            ]
            * 100,
        )
        order = self.store.create(body)
        self.assertEqual(order["customer"], "An")
        self.assertEqual(order["items"][0]["name"], "Sách")
        self.assertEqual(order["total"], 100_000_000_000_000_000)

    def test_state_dependent_links(self):
        expected = {
            "CREATED": {"self", "collection", "update", "delete", "pay", "cancel"},
            "PAID": {"self", "collection", "ship"},
            "CANCELLED": {"self", "collection", "delete"},
            "SHIPPED": {"self", "collection"},
        }
        for status, links in expected.items():
            with self.subTest(status=status):
                order = self.state(status)
                self.assertEqual(set(order["_links"]), links)
                self.assertEqual(order["status"], status)

    def test_every_forbidden_transition_preserves_state(self):
        allowed = {("CREATED", "pay"), ("CREATED", "cancel"), ("PAID", "ship")}
        for status in ["CREATED", "PAID", "CANCELLED", "SHIPPED"]:
            for action in ["pay", "cancel", "ship"]:
                if (status, action) in allowed:
                    continue
                order = self.state(status)
                with (
                    self.subTest(status=status, action=action),
                    self.assertRaises(OrderError) as caught,
                ):
                    self.store.transition(order["id"], action)
                self.assertEqual(caught.exception.status, 409)
                self.assertEqual(self.store.get(order["id"]), order)

    def test_replace_and_delete_permissions(self):
        for status in ["CREATED", "PAID", "CANCELLED", "SHIPPED"]:
            order = self.state(status)
            if status != "CREATED":
                with self.assertRaises(OrderError):
                    self.store.replace(order["id"], self.body)
            if status in {"CREATED", "CANCELLED"}:
                self.assertTrue(self.store.delete(order["id"])["deleted"])
                with self.assertRaises(OrderError) as caught:
                    self.store.get(order["id"])
                self.assertEqual(caught.exception.status, 404)
            else:
                with self.assertRaises(OrderError) as caught:
                    self.store.delete(order["id"])
                self.assertEqual(caught.exception.status, 409)
                self.assertEqual(self.store.get(order["id"]), order)

    def test_get_and_put_do_not_add_side_effects(self):
        original = self.store.create(self.body)
        self.assertEqual(self.store.get(original["id"]), original)
        changed = OrderWrite(**{**BODY, "customer": "Bình"})
        once = self.store.replace(original["id"], changed)
        self.assertEqual(self.store.replace(original["id"], changed), once)
        self.assertEqual(len(self.store.list()), 1)

    def test_returned_snapshots_cannot_mutate_store(self):
        order = self.store.create(self.body)
        snapshot = deepcopy(order)
        order["items"][0]["quantity"] = 999
        order["_links"]["pay"]["href"] = "/bad"
        self.assertEqual(self.store.get(order["id"]), snapshot)

    def test_atomic_pay_delete(self):
        for _ in range(20):
            order = self.store.create(self.body)

            def run(action):
                try:
                    return (
                        self.store.transition(order["id"], "pay")
                        if action == "pay"
                        else self.store.delete(order["id"])
                    )
                except OrderError as exc:
                    return exc.status

            with ThreadPoolExecutor(2) as pool:
                results = list(pool.map(run, ["pay", "delete"]))
            self.assertEqual(sum(isinstance(result, dict) for result in results), 1)

    def test_seed_is_optional_and_102_is_unpaid(self):
        self.assertEqual(self.store.list(), [])
        demo = OrderStore(seed_demo=True)
        self.assertEqual(demo.get(102)["status"], "CREATED")
        self.assertEqual(demo.create(self.body)["id"], 103)
