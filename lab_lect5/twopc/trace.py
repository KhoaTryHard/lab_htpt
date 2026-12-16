"""Ghi moc thoi gian va ghep trace cua cac tien trinh tren cung may.
nodes.py ghi su kien; harness.py ghep log de cli.py trinh bay demo."""

import sys
import time


def write_trace(node, message, stream=None):
    print(
        f"{time.perf_counter_ns()}\t[{node}] {message}",
        file=stream if stream is not None else sys.stdout,
        flush=True,
    )


def merge_traces(logs, *, compact=False):
    events = []
    for log in logs:
        for line in log.splitlines():
            timestamp, message = line.split("\t", 1)
            events.append((int(timestamp), message))
    events.sort(key=lambda event: event[0])
    return [
        message
        for _, message in events
        if not compact or ("LISTEN " not in message and " Log INIT " not in message)
    ]
