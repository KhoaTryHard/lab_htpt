import json
import secrets
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

import httpx
import jwt
import yaml

from order_service_lab.api import create_app
from order_service_lab.auth import issue_token
from order_service_lab.contract import (
    load_contract,
    validate_contract,
    validate_response,
    yaml_text,
)
from order_service_lab.harness import ROOT, Service
from tests.test_domain import BODY


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.service = Service(
            Path(cls.temp.name) / "server", seed_demo=False
        ).__enter__()
        cls.client = cls.service.client

    @classmethod
    def tearDownClass(cls):
        cls.service.close()
        try:
            if not cls.service.cleanup_verified or cls.service.forced_stop:
                raise AssertionError("HTTP test server did not shut down gracefully")
        finally:
            cls.temp.cleanup()

    def request(self, method, path, expected, **kwargs):
        response = self.client.request(method, path, **kwargs)
        self.assertEqual(response.status_code, expected, response.text)
        suffix = path.removeprefix("/api/v1/orders").strip("/").split("/")
        template = "/api/v1/orders" + ("/{id}" if path != "/api/v1/orders" else "")
        if len(suffix) == 2:
            template += "/" + suffix[1]
        validate_response(response, template, method)
        event = self.service.event(response)
        self.assertEqual(event["status"], response.status_code)
        self.assertEqual(event["jwt_validated"], expected != 401)
        self.assertEqual(response.headers["cache-control"], "no-store")
        return response

    def create(self):
        response = self.request("POST", "/api/v1/orders", 201, json=deepcopy(BODY))
        order = response.json()
        self.assertEqual(response.headers["location"], order["_links"]["self"]["href"])
        return order

    def follow(self, order, relation, expected=200, **kwargs):
        link = order["_links"][relation]
        return self.request(link["method"], link["href"], expected, **kwargs)

    def test_crud_and_http_semantics(self):
        order = self.create()
        self.assertEqual(self.follow(order, "self").json(), order)
        body = {
            **BODY,
            "customer": "Bình",
            "items": [{"name": "Bút", "quantity": 3, "unit_price": 10000}],
        }
        replacement = self.follow(order, "update", json=body).json()
        self.assertEqual(replacement["items"], body["items"])
        self.assertEqual(replacement["total"], 30000)
        self.assertEqual(self.follow(order, "update", json=body).json(), replacement)
        self.follow(order, "delete")
        self.follow(order, "self", 404)
        self.follow(order, "delete", 404)

    def test_post_is_non_idempotent(self):
        self.assertNotEqual(self.create()["id"], self.create()["id"])

    def test_list_includes_hypermedia(self):
        order = self.create()
        response = self.request("GET", "/api/v1/orders", 200).json()
        self.assertIn(order, response["orders"])
        self.assertEqual(
            response["_links"]["create"], {"href": "/api/v1/orders", "method": "POST"}
        )

    def test_pay_ship_links_and_forbidden_operations(self):
        order = self.create()
        paid = self.follow(order, "pay").json()
        self.assertEqual(set(paid["_links"]), {"self", "collection", "ship"})
        path = order["_links"]["self"]["href"]
        response = self.request("DELETE", path, 409)
        self.assertEqual(
            response.json()["error"]["message"], "Cannot delete paid order."
        )
        self.request("PUT", path, 409, json=BODY)
        self.request("POST", path + "/cancel", 409)
        self.request("POST", path + "/pay", 409)
        self.assertEqual(self.follow(paid, "self").json(), paid)
        shipped = self.follow(paid, "ship").json()
        self.assertEqual(shipped["status"], "SHIPPED")
        self.assertEqual(set(shipped["_links"]), {"self", "collection"})
        for action in ("pay", "cancel", "ship"):
            self.request("POST", path + "/" + action, 409)
        self.request("PUT", path, 409, json=BODY)
        self.request("DELETE", path, 409)

    def test_cancel_and_invalid_shipping(self):
        order = self.create()
        path = order["_links"]["self"]["href"]
        self.request("POST", path + "/ship", 409)
        cancelled = self.follow(order, "cancel").json()
        self.assertEqual(cancelled["status"], "CANCELLED")
        self.assertEqual(set(cancelled["_links"]), {"self", "collection", "delete"})
        for action in ("pay", "cancel", "ship"):
            self.request("POST", path + "/" + action, 409)
        self.request("PUT", path, 409, json=BODY)
        self.follow(cancelled, "delete")

    def test_invalid_bodies_return_400_never_422(self):
        path = self.create()["_links"]["self"]["href"]
        bodies = [
            {},
            {**BODY, "items": []},
            {**BODY, "status": "PAID"},
            {**BODY, "customer": " "},
            {**BODY, "items": [{**BODY["items"][0], "quantity": "2"}]},
        ]
        for method, target in [("POST", "/api/v1/orders"), ("PUT", path)]:
            for body in bodies:
                with self.subTest(method=method, body=body):
                    self.request(method, target, 400, json=body)
            self.request(
                method,
                target,
                400,
                content=b"{bad json",
                headers={"Content-Type": "application/json"},
            )
            self.request(method, target, 400)

    def test_invalid_path_and_unknown_ids(self):
        for invalid in ["abc", "0", "-1", "1.5"]:
            for method in ["GET", "PUT", "DELETE"]:
                self.request(
                    method,
                    "/api/v1/orders/" + invalid,
                    400,
                    **({"json": BODY} if method == "PUT" else {}),
                )
        path = "/api/v1/orders/9999999"
        for method in ["GET", "PUT", "DELETE"]:
            self.request(
                method, path, 404, **({"json": BODY} if method == "PUT" else {})
            )
        for action in ["pay", "cancel", "ship"]:
            self.request("POST", path + "/" + action, 404)

    def test_authentication_protects_every_order_operation(self):
        path = self.create()["_links"]["self"]["href"]
        operations = [
            ("GET", "/api/v1/orders"),
            ("POST", "/api/v1/orders"),
            ("GET", path),
            ("PUT", path),
            ("DELETE", path),
        ]
        operations += [
            ("POST", path + "/" + action) for action in ["pay", "cancel", "ship"]
        ]
        with httpx.Client(
            base_url=self.service.url, trust_env=False
        ) as unauthenticated:
            for method, target in operations:
                response = unauthenticated.request(method, target, json=BODY)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["www-authenticate"], "Bearer")
        self.assertEqual(self.client.get(path).json()["status"], "CREATED")

    def test_jwt_rejects_all_invalid_claims_and_algorithms(self):
        settings = self.service.settings
        now = int(time.time())
        valid = {
            "sub": "student",
            "iat": now,
            "exp": now + 900,
            "iss": settings.issuer,
            "aud": settings.audience,
        }
        claims = [
            {**valid, "exp": now - 5},
            {**valid, "iss": "wrong"},
            {**valid, "aud": "wrong"},
            {**valid, "iat": now + 300},
            {**valid, "sub": ""},
            {**valid, "sub": " "},
        ] + [{k: v for k, v in valid.items() if k != field} for field in valid]
        tokens = [
            jwt.encode(claim, settings.secret, algorithm="HS256") for claim in claims
        ]
        tokens += [
            jwt.encode(valid, secrets.token_hex(32), algorithm="HS256"),
            jwt.encode(valid, settings.secret, algorithm="HS384"),
            jwt.encode(valid, "", algorithm="none"),
            "not-a-jwt",
        ]
        order = self.create()
        path = order["_links"]["self"]["href"]
        for token in tokens:
            with self.subTest(token_kind=token[:15]):
                self.request(
                    "POST",
                    path + "/pay",
                    401,
                    headers={"Authorization": "Bearer " + token},
                )
        self.assertEqual(self.client.get(path).json(), order)

    def test_stateless_valid_token_and_case_insensitive_scheme(self):
        token = issue_token(self.service.settings, "another-student")
        self.request(
            "GET", "/api/v1/orders", 200, headers={"Authorization": "bEaReR " + token}
        )
        self.request(
            "GET", "/api/v1/orders", 401, headers={"Authorization": "Basic abc"}
        )

    def test_atomic_pay_delete_over_http(self):
        for _ in range(8):
            order = self.create()
            path = order["_links"]["self"]["href"]

            def send(action):
                return (
                    self.client.post(path + "/pay")
                    if action == "pay"
                    else self.client.delete(path)
                )

            with ThreadPoolExecutor(2) as pool:
                responses = list(pool.map(send, ["pay", "delete"]))
            statuses = [response.status_code for response in responses]
            self.assertIn(statuses, [[200, 409], [404, 200]])
            final = self.client.get(path)
            if statuses[0] == 200:
                self.assertEqual(final.json()["status"], "PAID")
            else:
                self.assertEqual(final.status_code, 404)

    def test_contract_valid_and_runtime_documents_identical(self):
        document = validate_contract()
        self.assertEqual(document["openapi"], "3.0.3")
        self.assertEqual(self.client.get("/openapi.json").json(), document)
        self.assertEqual(self.client.get("/openapi.yaml").text, yaml_text())
        self.assertEqual(
            (ROOT / "openapi.yaml").read_text(encoding="utf-8"), yaml_text()
        )
        self.assertEqual(yaml.safe_load(yaml_text()), load_contract())
        self.assertIn("/openapi.json", self.client.get("/docs").text)

    def test_contract_paths_and_methods_match_registered_routes(self):
        expected = {
            (path, method.upper())
            for path, value in load_contract()["paths"].items()
            for method in value
            if method != "parameters"
        }
        actual = {
            (route.path, method)
            for route in create_app().routes
            if route.path.startswith("/api/v1/orders")
            for method in route.methods
        }
        self.assertEqual(actual, expected)

    def test_trace_contains_no_secret_or_bearer_token(self):
        self.request("GET", "/api/v1/orders", 200)
        text = (self.service.directory / "trace.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(self.service.settings.secret, text)
        self.assertNotIn("Bearer eyJ", text)
        self.assertNotIn("eyJ", text)
        for line in text.splitlines():
            event = json.loads(line)
            self.assertIn(event["status"], [200, 201, 400, 401, 404, 409])
