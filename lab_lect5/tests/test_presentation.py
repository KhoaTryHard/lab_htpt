"""Kiem thu lenh demo mac dinh, trace theo thoi gian va ket qua doi chieu WAL.
Dung cli.py, harness.py, trace.py va state.py trong goi twopc."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from twopc.cli import main
from twopc.config import PARTICIPANTS, Config
from twopc.harness import LAB_SCENARIOS, PROJECT_ROOT
from twopc.state import replay_participant
from twopc.trace import merge_traces


class PresentationTests(unittest.TestCase):
    def command(self, directory, *args):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "twopc",
                "demo",
                "--output-dir",
                str(directory),
                *args,
            ],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )

    def test_merge_preserves_event_order_across_nodes_and_restart(self):
        logs = [
            "10\t[COORD] LISTEN first\n20\t[COORD] request\n"
            "50\t[COORD] crash\n80\t[COORD] LISTEN restart\n90\t[COORD] recovery\n",
            "30\t[P1] Tx 101 Log INIT (fsync)\n40\t[P1] vote\n",
            "60\t[SYSTEM] READY observed\n70\t[SYSTEM] restart\n",
        ]
        self.assertEqual(
            merge_traces(logs, compact=True),
            [
                "[COORD] request",
                "[P1] vote",
                "[COORD] crash",
                "[SYSTEM] READY observed",
                "[SYSTEM] restart",
                "[COORD] recovery",
            ],
        )
        self.assertEqual(len(merge_traces(logs)), 9)

    def test_default_demo_runs_three_scenarios_and_reports_durable_results(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "demo"
            result = self.command(output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            report = json.loads((output / "results.json").read_text(encoding="utf-8"))
            self.assertEqual(
                [r["scenario"] for r in report["results"]], list(LAB_SCENARIOS)
            )
            self.assertEqual(result.stdout.count("=== DEMO "), 3)
            self.assertEqual(result.stdout.count(str(output.resolve())), 1)
            self.assertNotIn("LISTEN", result.stdout)
            self.assertNotIn("\t", result.stdout)
            for scenario, expected, values in zip(
                report["results"],
                ("GLOBAL_COMMIT", "GLOBAL_ABORT", "GLOBAL_ABORT"),
                ((10, 20, 30), (0, 0, 0), (0, 0, 0)),
            ):
                self.assertTrue(scenario["passed"])
                (evidence,) = scenario["transactions"]
                self.assertEqual(evidence["decision"], expected)
                self.assertTrue(evidence["completed"] and evidence["wal_ended"])
                self.assertEqual(evidence["acked"], list(PARTICIPANTS))
                config = Config.load(Path(scenario["artifacts"]) / "config.json")
                for node, value in zip(PARTICIPANTS, values):
                    raw = (config.data_dir / node / "wal.jsonl").read_text(
                        encoding="utf-8"
                    )
                    records = [json.loads(line) for line in raw.splitlines()]
                    transactions, store, locks = replay_participant(
                        records[1:], config.initial_values
                    )
                    self.assertEqual(transactions["101"].decision, expected)
                    self.assertEqual(store["x"], value)
                    self.assertEqual(evidence["values"][node], store["x"])
                    self.assertEqual(evidence["locks"][node], locks)
                    self.assertEqual(locks, {})
                coord = (config.data_dir / "COORD" / "wal.jsonl").read_text(
                    encoding="utf-8"
                )
                self.assertEqual(json.loads(coord.splitlines()[-1])["event"], "END_2PC")
                trace = (Path(scenario["artifacts"]) / "trace.txt").read_text(
                    encoding="utf-8"
                )
                end = trace.index("[COORD] Tx 101 Log END_2PC")
                summary = trace.index("[SYSTEM] Tx 101:")
                self.assertLess(end, summary)
                for node in PARTICIPANTS:
                    local = trace.index(f"[{node}] Tx 101 Log {expected}")
                    ack = trace.index(f"[COORD] Tx 101 Nhan ACK tu {node}")
                    self.assertLess(local, ack)
                    self.assertLess(ack, end)
            recovery = result.stdout.split("=== DEMO 3/3:", 1)[1]
            crash = recovery.index("FAILPOINT before_decision")
            restart = recovery.index("Khoi dong lai COORD")
            for node in PARTICIPANTS:
                ready = recovery.index(f"STATUS {node}: READY, khoa x=101, GET x=0")
                self.assertLess(crash, ready)
                self.assertLess(ready, restart)
            self.assertLess(restart, recovery.index("RECOVER WAIT"))

    def test_quiet_lost_ack_reports_json_and_only_received_acks(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "quiet"
            result = self.command(output, "--scenario", "lost-ack", "--quiet")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            (scenario,) = report["results"]
            self.assertTrue(scenario["completed"])
            self.assertEqual(scenario["decision"], "GLOBAL_COMMIT")
            trace = (Path(scenario["artifacts"]) / "trace.txt").read_text(
                encoding="utf-8"
            )
            self.assertLess(
                trace.index("FAILPOINT drop_ack"), trace.index("Nhan ACK tu P1")
            )
            self.assertEqual(trace.count("Nhan ACK tu P1"), 1)
            self.assertEqual(trace.count("[P1] Tx 101 Log GLOBAL_COMMIT"), 1)

    def test_failure_returns_nonzero_without_success_report(self):
        with tempfile.TemporaryDirectory() as directory:
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                with patch(
                    "twopc.cli.exercise",
                    side_effect=AssertionError("injected demo failure"),
                ):
                    code = main(
                        ["demo", "--output-dir", str(Path(directory) / "failed")]
                    )
            self.assertEqual(code, 1)
            self.assertIn("injected demo failure", stderr.getvalue())
            self.assertNotIn("KET QUA KIEM CHUNG", stdout.getvalue())
            self.assertNotIn("hoan tat", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
