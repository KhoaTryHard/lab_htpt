"""Contract OpenAPI 3.0.3 là nguồn chung cho YAML, JSON và Swagger UI."""

from importlib.resources import files
from urllib.parse import urlsplit

import yaml
from jsonschema import Draft4Validator
from openapi_spec_validator import validate


def yaml_text():
    return (
        files("order_service_lab").joinpath("openapi.yaml").read_text(encoding="utf-8")
    )


def load_contract():
    return yaml.safe_load(yaml_text())


def validate_contract():
    contract = load_contract()
    if contract["openapi"] != "3.0.3":
        raise ValueError("The lab requires OpenAPI 3.0.3")
    validate(contract)
    return contract


def template_for_path(path, method):
    """Tìm operation trong contract, gồm cả ID lỗi để kiểm chứng response 400."""
    segments = urlsplit(path).path.split("/")
    for template, operations in load_contract()["paths"].items():
        parts = template.split("/")
        if method.lower() not in operations or len(parts) != len(segments):
            continue
        if all(
            expected == actual
            or (expected.startswith("{") and expected.endswith("}") and bool(actual))
            for expected, actual in zip(parts, segments, strict=True)
        ):
            return template
    raise ValueError(f"Operation absent from contract: {method} {path}")


def resolve(document, node):
    if "$ref" not in node:
        return node
    reference = node["$ref"]
    if not reference.startswith("#/"):
        raise ValueError("Only local contract references are supported")
    result = document
    for part in reference[2:].split("/"):
        result = result[part.replace("~1", "/").replace("~0", "~")]
    return resolve(document, result)


def expand(document, node):
    if isinstance(node, dict):
        node = resolve(document, node)
        return {key: expand(document, value) for key, value in node.items()}
    if isinstance(node, list):
        return [expand(document, value) for value in node]
    return node


def validate_response(response, template, method):
    document = load_contract()
    definition = document["paths"][template][method.lower()]
    spec = resolve(document, definition["responses"][str(response.status_code)])
    schema = expand(document, spec["content"]["application/json"]["schema"])
    Draft4Validator(schema).validate(response.json())
    if not response.headers.get("content-type", "").startswith("application/json"):
        raise ValueError("Expected a JSON response")
    for header in spec.get("headers", {}):
        if header not in response.headers:
            raise ValueError(f"Missing documented response header: {header}")
