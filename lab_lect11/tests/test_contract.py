"""Bảo vệ nhận diện operation khi dùng chung contract cho demo và HTTP tests."""

import unittest

import httpx
from jsonschema import ValidationError

from order_service_lab.contract import template_for_path, validate_response


class ContractTests(unittest.TestCase):
    def test_collection_resource_and_actions_match_correct_template(self):
        cases = [
            ("/api/v1/orders", "GET", "/api/v1/orders"),
            ("/api/v1/orders", "POST", "/api/v1/orders"),
            ("/api/v1/orders/102?detail=1", "GET", "/api/v1/orders/{id}"),
            ("/api/v1/orders/abc", "PUT", "/api/v1/orders/{id}"),
            ("/api/v1/orders/102", "DELETE", "/api/v1/orders/{id}"),
            ("/api/v1/orders/102/pay", "POST", "/api/v1/orders/{id}/pay"),
            ("/api/v1/orders/102/cancel", "POST", "/api/v1/orders/{id}/cancel"),
            ("/api/v1/orders/102/ship", "POST", "/api/v1/orders/{id}/ship"),
        ]
        for path, method, expected in cases:
            with self.subTest(path=path, method=method):
                self.assertEqual(template_for_path(path, method), expected)

    def test_unknown_path_or_method_is_not_assigned_an_operation(self):
        cases = [
            ("/api/v1/orders", "PATCH"),
            ("/api/v1/orders/102/pay", "GET"),
            ("/api/v1/orders/102/refund", "POST"),
            ("/api/v1/orders//pay", "POST"),
            ("/api/v1/orders/102/pay/extra", "POST"),
            ("/api/v1/orders-extra", "GET"),
        ]
        for path, method in cases:
            with self.subTest(path=path, method=method), self.assertRaises(ValueError):
                template_for_path(path, method)

    def test_schema_and_required_headers_reject_invalid_http_responses(self):
        invalid = httpx.Response(200, json={"orders": []})
        with self.assertRaises(ValidationError):
            validate_response(invalid, "/api/v1/orders", "GET")
        unauthorized = httpx.Response(
            401, json={"error": {"code": "UNAUTHORIZED", "message": "Missing JWT"}}
        )
        with self.assertRaisesRegex(ValueError, "WWW-Authenticate"):
            validate_response(unauthorized, "/api/v1/orders", "GET")
