"""Kiem tra may khach JavaScript qua HTTP va ma kiem tra du lieu tai tu may chu."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from latency_lab.client import NodeClient
from latency_lab.processes import LabServices
from test.support import free_ports


@pytest.fixture
def services():
    server_port, proxy_port = free_ports()
    with LabServices(server_port=server_port, proxy_port=proxy_port) as running:
        yield running


def test_real_http_outcomes_and_round_trip(services, valid) -> None:
    with NodeClient(f"http://127.0.0.1:{services.proxy_port}") as client:
        invalid = {**valid, "email": "broken"}
        local = client.submit(invalid, mode="client", rtt=500)
        assert local["outcome"] == "client-validation-error"
        assert local["http_status"] is None
        assert local["http_request_count"] == 0
        assert local["request_body_bytes"] == local["response_body_bytes"] == 0
        assert local["feedback_ms"] < 250
        remote = client.submit(invalid, mode="server", rtt=500)
        assert remote["http_status"] == 422
        assert remote["code"] == "VALIDATION_ERROR"
        assert remote["http_request_count"] == 1
        assert remote["feedback_ms"] >= 450
        assert remote["request_body_bytes"] > 0
        assert remote["response_body_bytes"] > 0

        for mode in ("server", "client"):
            payload = {**valid, "email": f"{mode}@example.test"}
            assert client.submit(payload, mode=mode, rtt=0)["http_status"] == 201
            duplicate = client.submit(payload, mode=mode, rtt=200)
            assert duplicate["http_status"] == 409
            assert duplicate["code"] == "EMAIL_EXISTS"
            assert duplicate["http_request_count"] == 1
            assert duplicate["feedback_ms"] >= 180


def test_downloaded_module_is_executed_once_and_local_errors_send_no_request(valid) -> None:
    observed = []
    # Quy tac rieng giup xac nhan may khach thuc thi ma tai tu may chu.
    source = (
        b"export function validateRegistration() { "
        b"return {valid:false,errors:{email:'REMOTE_RULE'}}; }"
    )

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            observed.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", str(len(source)))
            self.end_headers()
            self.wfile.write(source)

        def do_POST(self):
            observed.append(self.path)
            payload = self.rfile.read(int(self.headers["Content-Length"]))
            assert json.loads(payload) == valid
            body = b'{"ok":true}'
            self.send_response(201)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with NodeClient(f"http://127.0.0.1:{server.server_port}") as client:
            for _ in range(2):
                result = client.submit(valid, mode="client", rtt=0)
                assert result["errors"] == {"email": "REMOTE_RULE"}
                assert result["http_request_count"] == 0
            assert observed == ["/shared/validation.mjs"]
            remote = client.submit(valid, mode="server", rtt=0)
            assert remote["http_status"] == 201
            assert remote["request_body_bytes"] == len(
                json.dumps(valid, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            )
            assert remote["response_body_bytes"] == len(b'{"ok":true}')
        assert observed == ["/shared/validation.mjs", "/api/register"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_network_failure_and_recovery(services, valid) -> None:
    with NodeClient(f"http://127.0.0.1:{services.proxy_port}") as client:
        services.stop()
        assert (
            client.submit({**valid, "email": "broken"}, mode="client", rtt=0)["outcome"]
            == "client-validation-error"
        )
        result = client.submit(valid, mode="client", rtt=0)
        assert result["outcome"] == "network-error"
        assert result["http_request_count"] == 1
        with services:
            assert client.submit(valid, mode="client", rtt=0)["http_status"] == 201


def test_download_failure_and_dead_client_are_reported(services, valid) -> None:
    with NodeClient(f"http://127.0.0.1:{services.proxy_port}") as client:
        client.process.kill()
        client.process.wait(timeout=5)
        with pytest.raises(RuntimeError, match="Node"):
            client.submit(valid, mode="client", rtt=0)
    _, unused_port = free_ports()
    with pytest.raises(RuntimeError, match="Node"):
        with NodeClient(f"http://127.0.0.1:{unused_port}"):
            pytest.fail("An unavailable module must fail startup")
