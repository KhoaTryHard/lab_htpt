"""Điều phối tiến trình thật bằng spawn; Pipe chỉ dành cho lệnh thử cục bộ."""

import multiprocessing
import socket
from pathlib import Path

from .client import client_worker
from .crypto import b64, new_key
from .server import server_worker


def receive(control, timeout=25):
    if not control.poll(timeout):
        raise TimeoutError("Worker did not respond")
    return control.recv()


class Cluster:
    def __init__(self, output, capacity=8, demo_time="10:00:00"):
        self.output = Path(output)
        self.capacity, self.demo_time = capacity, demo_time
        self.context = multiprocessing.get_context("spawn")
        self.processes, self.controls = {}, {}
        self.address = None
        self.cleanup = None

    def _spawn(self, name, target, config):
        parent, child = self.context.Pipe()
        process = self.context.Process(target=target, args=(config, child), name=name)
        process.start()
        child.close()
        self.processes[name], self.controls[name] = process, parent
        result = receive(parent)
        if not result.get("ok"):
            raise RuntimeError(f"{name}: {result}")
        return result

    def __enter__(self):
        self.output.mkdir(parents=True, exist_ok=True)
        credentials = {str(m): b64(new_key()) for m in range(1, self.capacity + 1)}
        try:
            result = self._spawn(
                "KEY_SERVER",
                server_worker,
                {
                    "capacity": self.capacity,
                    "credentials": credentials,
                    "roles": {
                        str(m): "Publisher" if m == 1 else "Subscriber"
                        for m in range(1, self.capacity + 1)
                    },
                    "demo_time": self.demo_time,
                    "trace": str(self.output / "trace/server.jsonl"),
                },
            )
            self.address = tuple(result["address"])
            for member in range(1, self.capacity + 1):
                self._spawn(
                    f"CLIENT_{member}",
                    client_worker,
                    {
                        "member": member,
                        "credential": credentials[str(member)],
                        "address": self.address,
                        "trace": str(self.output / f"trace/client-{member}.jsonl"),
                    },
                )
            return self
        except BaseException:
            self.close()
            raise

    def command(self, member, command):
        control = self.controls[f"CLIENT_{member}"]
        control.send(command)
        return receive(control)

    def request(self, member, op, **fields):
        return self.command(member, {"command": "request", "op": op, "fields": fields})

    def status(self, member):
        return self.command(member, {"command": "status"})

    def snapshot(self, member, name):
        return self.command(member, {"command": "snapshot", "name": name})

    def probe(self, member, envelope, snapshot=None, rekeys=()):
        return self.command(
            member,
            {
                "command": "probe",
                "envelope": envelope,
                "snapshot": snapshot,
                "rekeys": list(rekeys),
            },
        )

    def close(self):
        if self.cleanup is not None:
            return self.cleanup
        stopped, forced = {}, []
        # Đóng clients trước; không còn thao tác đổi khóa đang chạy.
        names = [n for n in self.processes if n != "KEY_SERVER"]
        names += [n for n in self.processes if n == "KEY_SERVER"]
        for name in names:
            process, control = self.processes[name], self.controls[name]
            try:
                if process.is_alive():
                    control.send({"command": "stop"})
                    stopped[name] = receive(control, 15).get("ok") is True
                else:
                    stopped[name] = False
            except (OSError, EOFError, TimeoutError):
                stopped[name] = False
            process.join(3)
            if process.is_alive():
                forced.append(name)
                process.terminate()
                process.join(3)
            control.close()
        port_closed = True
        if self.address:
            with socket.socket() as check:
                check.settimeout(0.5)
                port_closed = check.connect_ex(self.address) != 0
        exitcodes = {n: p.exitcode for n, p in self.processes.items()}
        self.cleanup = {
            "ok": all(stopped.values())
            and not forced
            and port_closed
            and all(code == 0 for code in exitcodes.values()),
            "stopped": stopped,
            "forced": forced,
            "port_closed": port_closed,
            "exitcodes": exitcodes,
        }
        return self.cleanup

    def __exit__(self, *_):
        self.close()
