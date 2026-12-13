"""Chay toan bo Lab 02 bang lenh python run.py tu bat ky thu muc nao."""

import sys
from pathlib import Path


if __name__ == "__main__":
    if sys.version_info < (3, 11):
        print("ERROR: Lab 02 requires Python 3.11 or newer.", file=sys.stderr)
        raise SystemExit(1)
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    from dht_lab.runner import main

    raise SystemExit(main())
