import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gossip_quorum_lab.cli import main
from gossip_quorum_lab.config import Config
from gossip_quorum_lab.demo import run_demo
from gossip_quorum_lab.harness import PROJECT_ROOT
from gossip_quorum_lab.model import NODES, REPLICAS
from gossip_quorum_lab.protocol import request
from gossip_quorum_lab.scenarios import slide38


class PresentationTests(unittest.TestCase):
    def test_one_cluster_live_output_and_rpc_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            output = Path(root) / "demo"
            lines = []
            observed_live = []

            def observe(line, **kwargs):
                self.assertTrue(kwargs.get("flush"), "progress must be flushed")
                lines.append(line)
                if line.startswith("[READ] NR=") or line.startswith("[S4] Memory"):
                    config = Config.load(output / "cluster/config.json")
                    state = request(config.addresses["S4"], {"op": "STATUS"})
                    self.assertTrue(
                        state["ready"],
                        "nodes must still be live when results are printed",
                    )
                    if line.startswith("[READ] NR="):
                        self.assertNotIn("user1", state["store"])
                    else:
                        self.assertEqual(
                            state["store"]["user1"],
                            {
                                "value": "Bob",
                                "version_number": 1,
                                "is_tombstone": False,
                            },
                        )
                    observed_live.append(line)

            with patch("builtins.print", side_effect=observe):
                result = run_demo(output=output)
            self.assertTrue(result["passed"])
            self.assertEqual(result["cluster_count"], 1)
            self.assertEqual(len(set(result["startup"]["process_ids"].values())), 6)
            self.assertEqual(set(result["startup"]["ready_nodes"]), set(NODES))
            self.assertTrue(result["cleanup_verified"])
            self.assertEqual(
                [s["scenario"] for s in result["scenarios"]],
                ["slide38", "push-pull", "background"],
            )
            self.assertEqual(len(observed_live), 2)
            self.assertLessEqual(len(lines), 40)
            slide, sync, background = [s["evidence"] for s in result["scenarios"]]
            self.assertEqual(slide["read"]["record"], slide["write"]["record"])
            self.assertFalse(slide["read_after_delete"]["found"])
            self.assertEqual(sync["exchange"]["pushed"], ["left"])
            self.assertEqual(sync["exchange"]["pulled"], ["right"])
            self.assertEqual(sync["after"]["S1"], sync["after"]["S5"])
            self.assertTrue(all(n != p for n, p in background["peer_samples"].items()))
            self.assertEqual(background["interval_seconds"], 2)
            traces = list((output / "cluster/trace").glob("*/trace.jsonl"))
            self.assertEqual(len(traces), 6)
            for path in traces:
                events = [
                    json.loads(line)
                    for line in path.read_text(encoding="utf-8").splitlines()
                ]
                self.assertEqual(sum(e["event"] == "ready" for e in events), 1)
                if path.parent.name in REPLICAS:
                    self.assertTrue(any(e["event"] == "gossip_tick" for e in events))

    def test_quiet_cli_emits_one_json_and_no_progress(self):
        with tempfile.TemporaryDirectory() as root:
            result = subprocess.run(
                [
                    sys.executable,
                    "-E",
                    "-S",
                    "-B",
                    "-m",
                    "gossip_quorum_lab",
                    "demo",
                    "--quiet",
                    "--output-dir",
                    str(Path(root) / "demo"),
                ],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads(result.stdout)
            self.assertTrue(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])
            self.assertEqual(summary["cluster_count"], 1)
            self.assertEqual(len(result.stdout.splitlines()), 1)
            self.assertEqual(result.stderr, "")

    def test_failed_step_stops_before_next_and_cleans_up(self):
        called = []

        def fail(cluster, emit):
            self.assertTrue(cluster.call("S1", "PING")["ready"])
            self.assertTrue(cluster.store("S1")["user1"]["is_tombstone"])
            called.append("failed")
            raise RuntimeError("injected failure after live quorum trace")

        def must_not_run(cluster, emit):
            self.fail("demo continued after failure")

        with tempfile.TemporaryDirectory() as root:
            parts = (
                ("slide38", "Slide 38", slide38),
                ("broken", "Failed step", fail),
                ("unused", "Unused", must_not_run),
            )
            output = io.StringIO()
            directory = Path(root) / "demo"
            with (
                patch("gossip_quorum_lab.presentation.PARTS", parts),
                contextlib.redirect_stdout(output),
            ):
                code = main(["demo", "--output-dir", str(directory)])
            self.assertEqual(code, 1)
            result = json.loads(
                (directory / "summary.json").read_text(encoding="utf-8")
            )
            self.assertFalse(result["passed"])
            self.assertTrue(result["cleanup_verified"])
            self.assertEqual(called, ["failed"])
            self.assertEqual(len(result["scenarios"]), 2)
            self.assertIn("[FAIL] broken: injected failure", output.getvalue())
            self.assertIn("CHUA DAT", output.getvalue())

    def test_keyboard_interrupt_closes_all_live_nodes(self):
        addresses = []

        def interrupt(cluster, emit):
            addresses.extend(cluster.config.addresses.values())
            self.assertTrue(all(p.poll() is None for p in cluster.processes.values()))
            raise KeyboardInterrupt

        with tempfile.TemporaryDirectory() as root:
            with patch(
                "gossip_quorum_lab.presentation.PARTS",
                (("interrupt", "Interrupt", interrupt),),
            ):
                errors = io.StringIO()
                with contextlib.redirect_stderr(errors):
                    code = main(
                        ["demo", "--quiet", "--output-dir", str(Path(root) / "demo")]
                    )
                self.assertEqual(code, 130)
                self.assertIn("Stopped by user", errors.getvalue())
            for address in addresses:
                with self.assertRaises(OSError):
                    request(address, {"op": "PING"}, timeout=0.2)
