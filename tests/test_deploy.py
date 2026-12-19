"""Declarative deployment with isolated loopback endpoints and temporary state."""

import http.client
import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from _reporter import remote_probe
from monitor.config import load_config

from project_tools.deploy import Deployment, deploy, deployment_lock

BASE = Path(__file__).resolve().parents[1]


class DeployTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "deploy.json"
        self.state = self.root / "state"
        self.private = self.state / "private"
        self.payload = {
            "version": 1,
            "state_dir": "state",
            "mcp": True,
            "interval": 5,
            "local_node": "node-a",
            "nodes": [
                {
                    "name": "node-a",
                    "address": "127.0.0.1",
                    "gpu": {
                        "provider": "dcgm",
                        "url": "http://127.0.0.1:1/metrics",
                        "processes": "none",
                    },
                }
            ],
        }
        self.command = [
            sys.executable,
            "-m",
            "project_tools",
            "deploy",
            "--config",
            str(self.path),
        ]
        self.save()

    def save(self, **changes):
        self.path.write_text(json.dumps({**self.payload, **changes}))

    def test_check_and_examples_do_not_write_or_launch(self):
        with (
            patch("subprocess.Popen", side_effect=AssertionError),
            redirect_stdout(StringIO()),
        ):
            deploy(self.path, check=True)
            for name in ("deploy.json", "deploy-cluster.json"):
                deploy(BASE / "examples" / name, check=True)
        self.assertFalse(self.state.exists())
        self.assertNotIn("agent_token", Deployment.model_json_schema()["properties"])

    def test_invalid_deployment_never_replaces_configs_or_prints_inputs(self):
        with redirect_stdout(StringIO()):
            deploy(self.path, prepare_only=True)
        before = {p: p.read_bytes() for p in self.state.rglob("*") if p.is_file()}
        for changes in [
            {"version": True},
            {"viewer_token": "private-value"},
            {"extra": True},
            {"nodes": []},
            {"interval": False},
            {"listen": "example.org"},
            {"port": 0},
            {"stale_after": 30, "interval": 30},
            {"local_node": "missing"},
            {"local_node": None},
            {"nodes": self.payload["nodes"] * 2},
            {"mcp": "true"},
            {"report_url": "https://user:private-value@example.org/api/node/report"},
            {"node_auth": "auto"},
            {"database": "state/agent.py"},
            {"nodes": [{**self.payload["nodes"][0], "ssh_key": "private-value"}]},
            {
                "nodes": [
                    {
                        **self.payload["nodes"][0],
                        "storage": {"smart": True, "devices": ["/dev/../etc/shadow"]},
                    }
                ]
            },
        ]:
            self.save(**changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError) as error:
                deploy(self.path, prepare_only=True)
            self.assertNotIn("private-value", str(error.exception))
        self.assertEqual(
            before, {p: p.read_bytes() for p in self.state.rglob("*") if p.is_file()}
        )

    def test_loopback_mcp_is_an_explicit_persisted_restriction(self):
        self.save(mcp="loopback")
        with redirect_stdout(StringIO()):
            deploy(self.path, prepare_only=True)
            first = load_config(self.private / "server.json")[0]
            self.assertTrue(first["mcp_local_only"])
            self.save(mcp=True)
            deploy(self.path, prepare_only=True)
            current = load_config(self.private / "server.json")[0]
            self.assertNotIn("mcp_local_only", current)
            self.assertEqual(first["mcp_token"], current["mcp_token"])

    def test_explicit_rotation_and_owned_outputs_only(self):
        with redirect_stdout(StringIO()):
            deploy(self.path, prepare_only=True)
            prior = load_config(self.private / "server.json")[0]
            unmanaged = self.private / "agents" / "scratch.json"
            unmanaged.write_text("leave this file intact")
            deploy(
                self.path, prepare_only=True, rotate_nodes=["node-a"], rotate_mcp=True
            )
            updated = load_config(self.private / "server.json")[0]
            self.assertEqual(unmanaged.read_text(), "leave this file intact")
            self.assertNotEqual(
                prior["hosts"][0]["agent_token"], updated["hosts"][0]["agent_token"]
            )
            self.assertNotEqual(prior["mcp_token"], updated["mcp_token"])
            self.assertEqual(prior["viewer_token"], updated["viewer_token"])
            self.assertEqual(
                (self.private / "mcp-token").read_text().strip(), updated["mcp_token"]
            )
            with self.assertRaises(ValueError):
                deploy(self.path, prepare_only=True, rotate_nodes=["absent"])
            self.assertEqual(load_config(self.private / "server.json")[0], updated)

    def test_deployment_cannot_replace_its_input_or_an_unmanaged_script(self):
        self.state.mkdir()
        script = self.state / "agent.py"
        script.write_text("other program")
        with self.assertRaises(ValueError):
            deploy(self.path, prepare_only=True)
        self.assertEqual(script.read_text(), "other program")
        script.write_text(json.dumps({**self.payload, "state_dir": "."}))
        with self.assertRaises(ValueError):
            deploy(script, prepare_only=True)
        self.assertFalse(self.private.exists())
        self.path.write_text('{"version":1,"version":1}')
        with self.assertRaisesRegex(ValueError, "重复"):
            deploy(self.path, check=True)

    def test_private_layout_mixed_modes_rotation_stability_and_lock(self):
        value = {
            "listen": "::",
            "report_url": "https://example.org/api/node/report",
            "nodes": self.payload["nodes"]
            + [
                {
                    "name": "other",
                    "address": "192.0.2.8",
                    "gpu": {"provider": "nvml"},
                    "auth": "bearer",
                    "storage": {"smart": True},
                }
            ],
        }
        self.save(**value)
        output = StringIO()
        with redirect_stdout(output):
            deploy(self.path, prepare_only=True)
            first = (self.private / "server.json").read_bytes()
            deploy(self.path, prepare_only=True)
        self.assertEqual(first, (self.private / "server.json").read_bytes())
        server, hosts, keys = load_config(self.private / "server.json")
        self.assertEqual(len(hosts), 2)
        self.assertEqual(keys["node-a"].mode, "hmac-sha256")
        self.assertEqual(keys["other"].mode, "bearer")
        local = remote_probe.load_reporter_config(self.private / "agents/node-a.json")
        remote = remote_probe.load_reporter_config(self.private / "agents/other.json")
        self.assertEqual(local["url"], "http://[::1]:8080/api/node/report")
        self.assertEqual(remote["url"], value["report_url"])
        self.assertTrue(remote["storage"]["smart"])
        self.assertEqual(remote["gpu"]["provider"], "nvml")
        for secret in (
            local["token"],
            remote["token"],
            server["viewer_token"],
            server["mcp_token"],
        ):
            self.assertNotIn(secret, output.getvalue())
            self.assertNotIn(secret, (self.state / "agent.py").read_text())
        for path in self.state.rglob("*"):
            self.assertEqual(
                path.stat().st_mode & 0o777, 0o700 if path.is_dir() else 0o600
            )
        self.assertFalse(list(self.root.rglob("*.sqlite3")))
        with (
            deployment_lock(self.state),
            self.assertRaisesRegex(ValueError, "运行中的部署"),
        ):
            deploy(self.path, prepare_only=True)
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                str(self.state / "agent.py"),
                "--check-config",
                str(self.private / "agents/other.json"),
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertNotIn(remote["token"], result.stdout + result.stderr)

    def test_busy_port_does_not_start_a_reporter(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(0.1)
            self.save(port=listener.getsockname()[1])
            result = subprocess.run(
                self.command,
                cwd=BASE,
                capture_output=True,
                timeout=15,
                text=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("端口", result.stderr)
            with self.assertRaises(TimeoutError):
                listener.accept()

    def test_one_command_start_poll_signed_updates_and_graceful_stop(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.save(port=port)

        def request(path, token, payload=None):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                conn.request(
                    "GET" if payload is None else "POST",
                    path,
                    None if payload is None else json.dumps(payload),
                    {
                        "Authorization": "Bearer " + token,
                        "Content-Type": "application/json",
                    },
                )
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                return json.loads(response.read())
            finally:
                conn.close()

        with subprocess.Popen(
            self.command,
            cwd=BASE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as proc:
            try:
                deadline = time.monotonic() + 20
                times = set()
                while time.monotonic() < deadline and proc.poll() is None:
                    try:
                        token = (self.private / "viewer-token").read_text().strip()
                        host = request("/api/overview", token)["hosts"][0]
                        if host["received_at"]:
                            times.add(host["received_at"])
                            if len(times) >= 2:
                                break
                    except (FileNotFoundError, ConnectionRefusedError):
                        pass
                    time.sleep(0.1)
                self.assertEqual(len(times), 2)
                self.assertIn("block_devices", host["system"])
                self.assertEqual(host["gpu_provider"], "dcgm")
                mcp = (self.private / "mcp-token").read_text().strip()
                result = request(
                    "/mcp",
                    mcp,
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {
                            "name": "node_metrics",
                            "arguments": {"host": "node-a"},
                        },
                    },
                )
                self.assertEqual(
                    result["result"]["structuredContent"]["received_at"],
                    host["received_at"],
                )
                self.assertTrue((self.state / "history.sqlite3").exists())
            finally:
                proc.terminate()
                stdout, stderr = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 0, stderr)
        for secret in (token, mcp):
            self.assertNotIn(secret, stdout + stderr)
        with self.assertRaises(ConnectionRefusedError):
            request("/healthz", token)
