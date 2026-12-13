"""Kiem tra toan bo node du kien trong vong qua yeu cau trang thai TCP."""

import argparse
import asyncio

from dht_lab.client import parse_endpoints
from dht_lab.readiness import wait_for_nodes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--seed", required=True, help="ALL expected members, comma-separated host:port"
    )
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--stable-rounds", type=int, default=2)
    args = parser.parse_args()
    asyncio.run(
        wait_for_nodes(parse_endpoints(args.seed), args.timeout, args.stable_rounds)
    )
    print("ring-ready")


if __name__ == "__main__":
    main()
