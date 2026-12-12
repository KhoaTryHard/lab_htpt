"""Diem khoi chay bai thuc hanh: uv run python -m latency_lab.demo."""

from latency_lab.benchmark import run


def main() -> None:
    raise SystemExit(run(demo=True))


if __name__ == "__main__":
    main()
