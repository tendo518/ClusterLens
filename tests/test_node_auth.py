"""Exercise the published reporter and the real receiver with mixed node policies."""

import hmac
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from _reporter import remote_probe
from monitor.__main__ import preflight
from monitor.config import load_config, parse_config
from monitor.server import MonitorServer
from monitor.service import MonitoringService, NodeAuthenticationError
from monitor.store import Store

from project_tools.configure import generate


class NodeAuthTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = "/api/node/report"
        self.url = "http://127.0.0.1:8080" + self.path
        self.nodes = [
            {"name": "red", "address": "192.0.2.1", "auth": "hmac-sha256"},
            {"name": "blue", "address": "192.0.2.2"},
        ]
        self.config = generate(self.root, self.nodes, self.url, mcp=True)
        self.red = remote_probe.load_reporter_config(self.root / "agents/red.json")
        self.blue = remote_probe.load_reporter_config(self.root / "agents/blue.json")

    def service(self):
        _, hosts, keys = load_config(self.root / "server.json")
        return MonitoringService(hosts, Store(self.root / "db"), credentials=keys)

    def start(self):
        server = MonitorServer(
            ("127.0.0.1", 0), self.service(), self.config["viewer_token"]
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"
        return server.server_port

    def sample(self, **values):
        return dict(
            {
                "version": 1,
                "host": "red",
                "collected_at": time.time(),
                "interval": 30,
                "report_id": str(uuid.uuid4()),
                "system": {"cpu_percent": 0},
                "gpus": [],
            },
            **values,
        )

    def test_signed_wire_and_legacy_bearer_are_independent(self):
        port = self.start()
        red = {**self.red, "url": self.base + self.path}
        report = self.sample()
        self.assertTrue(remote_probe.send_report(red, report)["accepted"])
        red["url"] = self.base + "/api/agent/report"
        self.assertTrue(remote_probe.send_report(red, report)["duplicate"])
        blue = {**self.blue, "url": self.base + self.path}
        self.assertTrue(
            remote_probe.send_report(blue, self.sample(host="blue"))["accepted"]
        )
        data = json.dumps(self.sample()).encode()
        header = remote_probe.report_authorization(self.red, data)
        self.assertNotIn(self.red["token"], header)
        known = hmac.digest(
            self.red["token"].encode(),
            b"ClusterLens/1\nPOST\n/api/node/report\n" + data,
            "sha256",
        )
        self.assertEqual(header, "ClusterLens-HMAC-SHA256 " + known.hex())
        for body, auth, path in (
            (data + b" ", header, self.path),
            (data.replace(b'"red"', b'"blue"'), header, self.path),
            (data, header, "/api/agent/report"),
            (data, "Bearer " + self.red["token"], self.path),
            (data, "Bearer " + self.config["mcp_token"], self.path),
            (
                data,
                remote_probe.report_authorization(
                    {**self.red, "token": blue["token"]}, data
                ),
                self.path,
            ),
            (data, [header, header], self.path),
        ):
            with self.subTest(path=path):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    conn.putrequest("POST", path)
                    conn.putheader("Content-Type", "application/json")
                    conn.putheader("Content-Length", str(len(body)))
                    for item in auth if isinstance(auth, list) else [auth]:
                        conn.putheader("Authorization", item)
                    conn.endheaders(body)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 401)
                    self.assertEqual(
                        json.loads(response.read()), {"error": "无效的节点上报身份"}
                    )
                finally:
                    conn.close()

    def test_reject_ambiguous_inputs_before_persistence(self):
        service = self.service()
        for body in (
            b'{"host":"red","host":"red"}',
            b'{"sample":1e999}',
            b"[" * 4000,
            bytes([255]),
        ):
            signature = remote_probe.report_authorization(self.red, body)
            with self.assertRaises(ValueError):
                service.ingest(body, signature, path=self.path)
        self.assertFalse(service.store.latest())
        config = self.root / "agents" / "red.json"
        config.write_text('{"auth":"bearer",' + config.read_text()[1:])
        with self.assertRaisesRegex(ValueError, "重复"):
            remote_probe.load_reporter_config(config)

    def test_signed_duplicates_across_restart_and_stale_reports(self):
        def send(payload, now=1000, key=None):
            data = json.dumps(payload).encode()
            return self.service().ingest(
                data,
                remote_probe.report_authorization(key or self.red, data),
                now=now,
                path=self.path,
            )

        first = self.sample(collected_at=1000)
        self.assertTrue(send(first)["accepted"])
        self.assertTrue(send(first)["duplicate"])
        with self.assertRaisesRegex(ValueError, "乱序"):
            send(self.sample(collected_at=999))
        with self.assertRaisesRegex(ValueError, "采样时间"):
            send(first, now=1061)
        with self.assertRaises(NodeAuthenticationError):
            self.service().ingest(first, "Bearer " + self.red["token"])
        updated = generate(self.root, self.nodes, self.url, rotate_nodes=["red"])
        self.assertEqual(updated["hosts"][1], self.config["hosts"][1])
        self.assertNotEqual(updated["hosts"][0], self.config["hosts"][0])
        self.assertEqual(updated["mcp_token"], self.config["mcp_token"])
        with self.assertRaises(NodeAuthenticationError):
            send(first)
        self.assertTrue(
            send(
                self.sample(collected_at=1001),
                key=remote_probe.load_reporter_config(self.root / "agents/red.json"),
            )["accepted"]
        )

    def test_invalid_modes_and_credential_reuse_are_rejected_before_writes(self):
        before = (self.root / "server.json").read_bytes()
        for mode in [None, True, "auto", "hmac", 0, []]:
            with self.assertRaises(ValueError):
                generate(self.root, [{**self.nodes[0], "auth": mode}], self.url)
            with self.assertRaises(ValueError):
                remote_probe.report_authorization({**self.red, "auth": mode}, b"sample")
        with self.assertRaises(ValueError):
            generate(self.root, self.nodes, self.url, rotate_nodes=["absent"])
        self.assertEqual((self.root / "server.json").read_bytes(), before)
        for token in (self.red["token"], self.config["viewer_token"], "short"):
            with self.assertRaises(ValueError) as error:
                parse_config({**self.config, "mcp_token": token})
            self.assertNotIn(token, str(error.exception))
        with (
            patch.dict(os.environ, CLUSTERLENS_VIEWER_TOKEN=self.config["mcp_token"]),
            self.assertRaises(ValueError),
        ):
            preflight(self.root / "server.json")
        mcp = self.root / "mcp-token"
        self.assertEqual(mcp.stat().st_mode & 0o777, 0o600)
        self.assertEqual(mcp.read_text().strip(), self.config["mcp_token"])
        self.assertNotIn(self.config["mcp_token"], json.dumps(self.red))
        self.assertNotIn(
            "mcp_token", generate(self.root, self.nodes, self.url, mcp=False)
        )
        self.assertFalse(mcp.exists())
