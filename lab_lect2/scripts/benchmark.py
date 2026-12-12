"""Chay benchmark doc lap, dung chung phan do hieu nang voi run.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dht_lab.benchmark import main


if __name__ == "__main__":
    main()
