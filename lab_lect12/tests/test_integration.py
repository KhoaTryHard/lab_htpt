import concurrent.futures
import contextlib
import io
import json
import re
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dfs_lab.demo import run_demo
from dfs_lab.harness import ROOT, Cluster
from dfs_lab.protocol import LabError, decode_data, encode_data, receive_frame, rpc
from dfs_lab.storage import FILE_PATH


class ProcessIntegrationTests(unittest.TestCase):
    def test_live_demo_matches_slide_and_has_correlated_rpc_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "demo"
            live = []
            lines = []

            def observe(line, **kwargs):
                self.assertTrue(kwargs.get("flush"))
                lines.append(line)
                if line.startswith("[SERVER] RPC WRITE acknowledged"):
                    address = json.loads(
                        (directory / "cluster/address.json").read_text()
                    )
                    state = rpc((address["host"], address["port"]), "STATUS")
                    self.assertFalse(state["under_replicated"])
                    self.assertTrue(state["nodes"]["DataNode_2"])
                    live.append(state)

            with patch("dfs_lab.demo.print", side_effect=observe):
                result = run_demo(directory)
            self.assertTrue(result["passed"], result)
            self.assertTrue(result["cleanup_verified"])
            self.assertEqual(len(set(result["process_ids"].values())), 4)
            self.assertEqual(set(result["exit_codes"].values()), {0})
            self.assertEqual(len(live), 1)
            text = "\n".join(lines)
            patterns = [
                r"\[CLIENT_1\] LOOKUP path='/docs/file.txt' -> Obtained FileHandle 0x[0-9A-F]+\.",
                r"\[CLIENT_1\] OPEN -> Fetched Attributes \(mtime=\d+\). Cached locally\.",
                r"\[CLIENT_2\] WRITE FileHandle 0x[0-9A-F]+ -> Modified server file \(mtime=\d+\)\.",
                r"\[CLIENT_1\] READ -> TTL expired\. Re-validated mtime \(\d+ != \d+\). Local cache invalidated!",
                r"\[HDFS_MASTER\] DataNode_2 failed! Re-replicating Chunk \d+ to DataNode_3 \(2x restored\)\.",
            ]
            positions = []
            for pattern in patterns:
                match = re.search(pattern, text)
                self.assertIsNotNone(match, pattern)
                positions.append(match.start())
            self.assertEqual(positions, sorted(positions))
            self.assertLessEqual(len(lines), 22)
            self.assertIn(
                "[CLIENT_2] CLOSE -> Dirty buffers flushed; server acknowledged.", text
            )
            self.assertLess(text.index("[CLIENT_2] CLOSE"), positions[2])
            self.assertEqual(len(re.findall(patterns[-1], text)), 1)
            traces = {}
            for path in (directory / "cluster/trace").glob("*.jsonl"):
                traces[path.stem] = [
                    json.loads(line)
                    for line in path.read_text(encoding="utf-8").splitlines()
                ]
            self.assertEqual(
                set(traces), {"SERVER", "CLIENT_1", "CLIENT_2", "CLIENT_3"}
            )
            server_requests = {
                e["request_id"] for e in traces["SERVER"] if e["event"] == "rpc_receive"
            }
            for role in ("CLIENT_1", "CLIENT_2", "CLIENT_3"):
                sent = {
                    e["request_id"] for e in traces[role] if e["event"] == "rpc_send"
                }
                self.assertTrue(sent)
                self.assertTrue(sent <= server_requests)
                self.assertEqual(
                    {e["pid"] for e in traces[role]}, {result["process_ids"][role]}
                )
            evidence = result["scenarios"][0]
            self.assertEqual(
                len(evidence["after_audit"]), len(evidence["before_audit"])
            )
            self.assertEqual(
                {e["node"] for e in evidence["after_audit"]},
                {"DataNode_1", "DataNode_3"},
            )
            restored = len(evidence["recovery"]["repairs"])
            self.assertIn(f"Recovered {restored}/{restored} chunks", text)
            self.assertEqual(result["output_dir"], ".")
            saved = (directory / "console.txt").read_text(encoding="utf-8")
            self.assertIn(
                "[EVIDENCE] summary.json (relative to this console.txt)", saved
            )
            self.assertNotIn(str(directory), saved)

    def test_incomplete_recovery_never_prints_full_success(self):
        original = Cluster.command
        for fault in ("missing_report", "missing_replica"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temp:

                def sabotage(cluster, role, op, **fields):
                    result = original(cluster, role, op, **fields)
                    if op == "FAIL_DATANODE":
                        if fault == "missing_report":
                            result["repairs"].pop()
                        else:
                            repair = result["repairs"][-1]
                            path = (
                                cluster.directory
                                / "storage"
                                / repair["target"]
                                / f"chunk_{repair['chunk_id']}.bin"
                            )
                            path.unlink()
                    return result

                output = io.StringIO()
                with (
                    patch.object(Cluster, "command", sabotage),
                    contextlib.redirect_stdout(output),
                ):
                    summary = run_demo(Path(temp) / "demo")
                self.assertFalse(summary["passed"])
                self.assertTrue(summary["cleanup_verified"])
                self.assertNotIn("Recovered ", output.getvalue())
                self.assertNotIn("(2x restored)", output.getvalue())
                self.assertIn("CHƯA ĐẠT", output.getvalue())

    def test_isolated_client_caches_and_concurrent_server_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            with Cluster(Path(temp), ttl=60, chunk_size=7) as cluster:
                one = cluster.command("CLIENT_1", "OPEN", path=FILE_PATH)
                two = cluster.command("CLIENT_2", "OPEN", path=FILE_PATH)
                self.assertEqual(one["handle"], two["handle"])
                self.assertFalse(cluster.command("CLIENT_3", "STATUS")["cache"])
                data_a, data_b = b"A" * 100, b"B" * 90
                cluster.command("CLIENT_1", "WRITE", data_b64=encode_data(data_a))
                cluster.command("CLIENT_2", "WRITE", data_b64=encode_data(data_b))
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [
                        pool.submit(cluster.command, role, "CLOSE")
                        for role in ("CLIENT_1", "CLIENT_2")
                    ]
                    results = [future.result() for future in futures]
                latest = max(results, key=lambda item: item["mtime"])
                self.assertNotEqual(results[0]["mtime"], results[1]["mtime"])
                opened = cluster.command("CLIENT_3", "OPEN", path=FILE_PATH)
                self.assertEqual(opened["mtime"], latest["mtime"])
                payload = decode_data(cluster.command("CLIENT_3", "READ")["data_b64"])
                self.assertEqual(payload, data_a if results[0] == latest else data_b)
                self.assertFalse(rpc(cluster.address, "STATUS")["under_replicated"])
            self.assertTrue(cluster.cleanup_verified)

    def test_bad_requests_do_not_crash_server(self):
        with tempfile.TemporaryDirectory() as temp, Cluster(Path(temp)) as cluster:
            for op, fields, code in (
                ("READ", {"handle": "bad"}, "BAD_HANDLE"),
                ("LOOKUP", {}, "BAD_REQUEST"),
                ("UNKNOWN", {}, "BAD_OPERATION"),
                ("LOOKUP", {"path": []}, "BAD_PATH"),
            ):
                with self.subTest(op=op), self.assertRaises(LabError) as ctx:
                    rpc(cluster.address, op, **fields)
                self.assertEqual(ctx.exception.code, code)
            with socket.create_connection(cluster.address, timeout=2) as sock:
                sock.sendall(struct.pack("!I", 2) + b"[]")
                response = receive_frame(sock)
                self.assertEqual(response["error"]["code"], "BAD_FRAME")
            self.assertTrue(rpc(cluster.address, "PING")["ready"])

    def test_server_disconnect_produces_error_and_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            with Cluster(Path(temp)) as cluster:
                cluster.processes["SERVER"].terminate()
                cluster.processes["SERVER"].wait(timeout=3)
                with self.assertRaises(LabError) as ctx:
                    cluster.command("CLIENT_1", "LOOKUP", path=FILE_PATH)
                self.assertEqual(ctx.exception.code, "UNAVAILABLE")
            self.assertTrue(cluster.cleanup_verified)

    def test_failed_demo_has_non_success_summary_and_no_child_processes(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch(
                "dfs_lab.demo.slide39", side_effect=RuntimeError("injected failure")
            ):
                with contextlib.redirect_stdout(io.StringIO()):
                    summary = run_demo(Path(temp) / "fail")
            self.assertFalse(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])
            self.assertIn("injected failure", summary["error"]["message"])

    def test_interrupt_is_recorded_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch("dfs_lab.demo.slide39", side_effect=KeyboardInterrupt):
                with contextlib.redirect_stdout(io.StringIO()):
                    summary = run_demo(Path(temp) / "interrupt")
            self.assertTrue(summary["interrupted"])
            self.assertFalse(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])

    def test_cli_all_scenarios_quiet_json_and_nonempty_output_protection(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "all"
            command = [
                sys.executable,
                "-E",
                "-S",
                "-B",
                "-m",
                "dfs_lab",
                "demo",
                "--scenario",
                "all",
                "--quiet",
                "--output-dir",
                str(directory),
            ]
            process = subprocess.run(
                command,
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=45,
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            self.assertEqual(len(process.stdout.splitlines()), 1)
            summary = json.loads(process.stdout)
            self.assertTrue(summary["passed"])
            self.assertTrue(summary["cleanup_verified"])
            self.assertEqual(len(summary["scenarios"]), 2)
            again = subprocess.run(
                command,
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=5,
            )
            self.assertEqual(again.returncode, 1)
            self.assertIn("OUTPUT_NOT_EMPTY", again.stderr)
