import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dfs_lab.harness import ROOT, Cluster
from dfs_lab.protocol import decode_data, rpc
from dfs_lab.storage import FILE_PATH


class ClientCLITests(unittest.TestCase):
    def run_client(self, cluster, directory, commands, worker=False):
        args = [
            sys.executable,
            "-E",
            "-S",
            "-B",
            "-m",
            "dfs_lab",
            "client",
            "--id",
            "CLIENT_3",
            "--port",
            str(cluster.address[1]),
            "--trace-dir",
            str(directory / "manual-trace"),
        ]
        if worker:
            args.append("--worker")
        result = subprocess.run(
            args,
            cwd=ROOT,
            input=commands,
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_interactive_client_keeps_dirty_buffer_and_displays_utf8_read(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            with Cluster(directory / "cluster") as cluster:
                text = "Nội dung từ terminal của giảng viên"
                commands = f'open {FILE_PATH}\nwrite "{text}"\nexit\nclose\nopen {FILE_PATH}\nread\nclose\nexit\n'
                output = self.run_client(cluster, directory, commands)
                self.assertIn("DIRTY_CACHE", output)
                self.assertIn(text, output)
                self.assertIn('"flushed": true', output)
                handle = rpc(cluster.address, "LOOKUP", path=FILE_PATH)["handle"]
                self.assertEqual(
                    decode_data(
                        rpc(cluster.address, "READ", handle=handle)["data_b64"]
                    ),
                    text.encode("utf-8"),
                )
            self.assertTrue(cluster.cleanup_verified)

    def test_worker_reports_bad_commands_and_continues_until_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            with Cluster(directory / "cluster") as cluster:
                commands = '[]\n{\n{"op":"LOOKUP","path":"/missing"}\n{"op":"EXIT"}\n'
                output = self.run_client(cluster, directory, commands, worker=True)
                messages = [json.loads(line) for line in output.splitlines()]
                self.assertTrue(messages[0]["ready"])
                self.assertEqual(
                    [m["error"]["code"] for m in messages[1:4]],
                    ["BAD_REQUEST", "BAD_REQUEST", "NOT_FOUND"],
                )
                self.assertTrue(messages[-1]["result"]["exiting"])
            self.assertTrue(cluster.cleanup_verified)
