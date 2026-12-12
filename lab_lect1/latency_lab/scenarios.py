"""Ma tran RTT, che do validation va du lieu dang ky cho phep do A/B."""

from typing import NamedTuple

RTTS = (0, 200, 500, 1000)
MODES = ("server", "client")


class Scenario(NamedTuple):
    """Du lieu dau vao va ket qua du kien khi validation tai server."""

    email: str
    outcome: str
    http_status: int
    code: str | None


SCENARIOS = {
    "invalid_format": Scenario("broken", "server-error", 422, "VALIDATION_ERROR"),
    "valid": Scenario("bench-valid@example.test", "success", 201, None),
    "duplicate": Scenario("taken@example.test", "server-error", 409, "EMAIL_EXISTS"),
}
