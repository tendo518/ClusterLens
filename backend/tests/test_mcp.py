"""Read-only MCP over real Streamable HTTP and the normal monitoring service."""

import base64
import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from monitor.api.mcp import _loopback
from monitor.mcp.protocol import LEGACY, MODERN, PREFIX
from monitor.models import Host
from monitor.server import MonitorServer
from monitor.service import MonitoringService
from monitor.store import Store
from test_api_contract import ALPHA, SECOND_ID, VIEWER, report

MCP_TOKEN = "fixture-mcp-token-read-only"
ACCEPT = "application/json, text/event-stream"


class MCPTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.service = MonitoringService(
            [Host("alpha", "192.0.2.1"), Host("beta", "192.0.2.2")],
            Store(Path(temp.name) / "mcp.sqlite3"),
            credentials={"alpha": ALPHA},
        )
        self.port = self.start(MCP_TOKEN)

    def start(self, token, local_only=False):
        server = MonitorServer(
            ("127.0.0.1", 0),
            self.service,
            VIEWER,
            mcp_token=token,
            mcp_local_only=local_only,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        return server.server_port

    def http(
        self, body=None, *, method="POST", path="/mcp", token=MCP_TOKEN, headers=None
    ):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            fields = {"Content-Type": "application/json", "Accept": ACCEPT}
            if token:
                fields["Authorization"] = "Bearer " + token
            conn.request(
                method,
                path,
                body if isinstance(body, bytes) else json.dumps(body),
                {**fields, **(headers or {})},
            )
            response = conn.getresponse()
            raw = response.read()
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            return response.status, json.loads(raw) if raw else None
        finally:
            conn.close()

    def rpc(self, method, params=None, **kwargs):
        return self.http(
            {"jsonrpc": "2.0", "id": 0, "method": method, "params": params or {}},
            **kwargs,
        )

    def call(self, name, args=None):
        status, message = self.rpc(
            "tools/call", {"name": name, "arguments": args or {}}
        )
        self.assertEqual(status, 200)
        self.assertEqual(message["id"], 0)
        result = message["result"]
        if not result["isError"]:
            self.assertEqual(
                json.loads(result["content"][0]["text"]), result["structuredContent"]
            )
        return result

    def test_strict_separate_credentials_and_machine_only_transport(self):
        for token in (None, VIEWER, ALPHA, "not-a-token"):
            self.assertEqual(self.http(b"broken", token=token)[0], 401)
        for path in ("/api/overview", "/api/runtime", "/api/history"):
            self.assertEqual(self.http(method="GET", path=path)[0], 401)
        self.assertEqual(self.http(report(), path="/api/node/report")[0], 401)
        self.assertEqual(self.http(headers={"Origin": "https://evil.invalid"})[0], 403)
        self.assertEqual(self.http(headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.http(headers={"Content-Encoding": "gzip"})[0], 415)
        self.assertEqual(self.http(headers={"Accept": "text/event-stream"})[0], 406)
        for method in ("GET", "HEAD", "DELETE"):
            self.assertEqual(self.http(method=method)[0], 405)
        self.assertEqual(self.http(b"x" * 65537)[0], 413)
        self.assertEqual(self.http(path="/mcp?token=abc")[0], 400)
        for token in (ALPHA, VIEWER, "short"):
            with self.assertRaises(ValueError):
                MonitorServer(("127.0.0.1", 0), self.service, VIEWER, mcp_token=token)
        self.port = self.start(None)
        self.assertEqual(self.rpc("tools/list")[0], 405)
        self.assertEqual(self.http(method="GET")[0], 404)

    def test_loopback_mode_uses_transport_peer_only(self):
        for host, expected in (
            ("localhost", False),
            ("127.0.0.1", True),
            ("::1", True),
            ("192.0.2.1", False),
        ):
            self.assertEqual(_loopback(SimpleNamespace(host=host)), expected)
        self.assertFalse(_loopback(None))
        self.port = self.start(MCP_TOKEN, local_only=True)
        self.assertEqual(
            self.rpc("tools/list", headers={"X-Forwarded-For": "192.0.2.2"})[0], 200
        )
        with patch("monitor.api.mcp._loopback", return_value=False):
            self.assertEqual(
                self.rpc("tools/list", headers={"X-Forwarded-For": "127.0.0.1"})[0], 403
            )

    def test_legacy_discovery_and_notifications(self):
        for version in (*LEGACY, "old-or-future"):
            status, message = self.rpc(
                "initialize",
                {
                    "protocolVersion": version,
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            )
            self.assertEqual(status, 200)
            self.assertEqual(
                message["result"]["protocolVersion"],
                version if version in LEGACY else LEGACY[0],
            )
            self.assertEqual(set(message["result"]["capabilities"]), {"tools"})
        self.assertEqual(
            self.http({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            (202, None),
        )
        self.assertEqual(self.rpc("ping")[1]["result"], {})
        tools = self.rpc("tools/list")[1]["result"]["tools"]
        self.assertEqual(
            {t["name"] for t in tools},
            {"cluster_overview", "node_metrics", "metrics_history"},
        )
        for tool in tools:
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            self.assertFalse(tool["inputSchema"]["additionalProperties"])

    def test_per_request_version_discovery_and_metadata(self):
        params = {
            "_meta": {
                PREFIX + "protocolVersion": MODERN,
                PREFIX + "clientCapabilities": {},
            }
        }
        headers = {"MCP-Protocol-Version": MODERN, "Mcp-Method": "server/discover"}
        status, message = self.rpc("server/discover", params, headers=headers)
        self.assertEqual(status, 200)
        self.assertIn(MODERN, message["result"]["supportedVersions"])
        self.assertEqual(message["result"]["resultType"], "complete")
        self.assertEqual(
            self.rpc("server/discover", {}, headers=headers)[1]["error"]["code"], -32602
        )
        self.assertEqual(
            self.rpc("tools/list", params, headers=headers)[1]["error"]["code"], -32020
        )
        headers["Mcp-Method"] = "tools/call"
        params["name"] = "cluster_overview"
        self.assertEqual(
            self.rpc("tools/call", params, headers=headers)[1]["error"]["code"], -32020
        )
        encoded = base64.b64encode(b"cluster_overview").decode()
        for name in ("cluster_overview", f"=?base64?{encoded}?="):
            headers["Mcp-Name"] = name
            self.assertFalse(
                self.rpc("tools/call", params, headers=headers)[1]["result"]["isError"]
            )
        headers["MCP-Protocol-Version"] = "unavailable"
        self.assertEqual(
            self.rpc("tools/call", params, headers=headers)[1]["error"]["code"], -32022
        )

    def test_collapsed_process_identities_nulls_freshness_and_history(self):
        now = time.time()
        payload = report(ts=now - 5, warnings=["untrusted text"])
        payload["gpus"][0].update(
            processes=[
                {"user": "private-user", "name": "/secret/program", "pid": 5678}
            ],
            utilization=0,
        )
        self.service.ingest(payload, "Bearer " + ALPHA, now=now - 5)
        first = self.call("cluster_overview", {"limit": 1})["structuredContent"]
        self.assertEqual(first["next_offset"], 1)
        self.assertEqual(first["counts"]["pending"], 1)
        self.assertEqual(first["counts"]["warning"], 1)
        self.assertEqual(first["hosts"][0]["gpu_utilization_percent"], 0)
        page = self.call("cluster_overview", {"status": "pending"})["structuredContent"]
        self.assertIsNone(page["hosts"][0]["cpu_percent"])
        detail = self.call("node_metrics", {"host": "alpha"})["structuredContent"]
        self.assertEqual(detail["gpus"][0]["process_count"], 1)
        for private in (
            MCP_TOKEN,
            VIEWER,
            ALPHA,
            "private-user",
            "/secret/program",
            "untrusted text",
            "192.0.2.1",
            "pid",
        ):
            self.assertNotIn(private, json.dumps(detail))
        result = self.call(
            "metrics_history",
            {"host": "alpha", "start": now - 30, "end": now, "include_points": True},
        )["structuredContent"]
        self.assertEqual(result["aggregate"]["avg_gpu"], 0)
        self.assertTrue(result["points"])
        self.assertNotIn("points", self.call("metrics_history")["structuredContent"])
        self.service.tick(now=now + 101)
        offline = self.call("node_metrics", {"host": "alpha"})["structuredContent"]
        self.assertEqual(offline["system"], {})
        self.assertIsNone(offline["gpu_count"])
        self.assertEqual(offline["gpus"], [])

    def test_disk_and_nvml_tools_include_measurements_and_omit_private_labels(self):
        now = time.time()
        payload = report(ts=now - 1, gpu_provider="nvml")
        payload["system"].update(
            hostname="internal-node-name",
            disk_read_bytes_s=0,
            disk_write_bytes_s=2048,
            block_devices=[{"name": "sda", "busy_percent": 50, "read_iops": 4}],
            smart=[{"device": "/dev/sda", "read_status": "ok", "temperature_c": 70}],
        )
        payload["gpus"][0].update(
            processes=[], processes_available=False, nvml={"performance_state": 0}
        )
        self.service.ingest(payload, "Bearer " + ALPHA, now=now - 1)
        node = self.call("node_metrics", {"host": "alpha"})["structuredContent"]
        self.assertNotIn("internal-node-name", str(node))
        self.assertEqual(node["gpus"][0]["nvml"]["performance_state"], 0)
        self.assertIsNone(node["gpus"][0]["process_count"])
        self.assertTrue(any("SMART" in alert for alert in node["alerts"]))
        overview = self.call("cluster_overview")["structuredContent"]["hosts"][0]
        self.assertEqual(overview["max_disk_busy_percent"], 50)
        self.assertEqual(overview["max_disk_temperature_c"], 70)
        self.assertEqual(overview["disk_read_bytes_s"], 0)
        aggregate = self.call("metrics_history", {"host": "alpha"})[
            "structuredContent"
        ]["aggregate"]
        self.assertEqual(aggregate["avg_disk_write_bytes_s"], 2048)
        self.assertEqual(aggregate["avg_disk_read_iops"], 4)
        self.service.ingest(
            report(ts=now, report_id=SECOND_ID, gpu_provider="nvml", gpus=[]),
            "Bearer " + ALPHA,
            now=now,
        )
        self.assertIsNone(
            self.call("node_metrics", {"host": "alpha"})["structuredContent"][
                "gpu_count"
            ]
        )

    def test_input_errors_cannot_trigger_writes_or_leak_values(self):
        with patch.object(self.service, "ingest") as ingest:
            self.assertEqual(self.rpc("ingest")[1]["error"]["code"], -32601)
            self.assertEqual(
                self.rpc("tools/call", {"name": "ingest"})[1]["error"]["code"], -32602
            )
            self.assertEqual(
                self.http(
                    {
                        "jsonrpc": "2.0",
                        "method": "tools/call",
                        "params": {"name": "ingest"},
                    }
                ),
                (202, None),
            )
            ingest.assert_not_called()
        for data in (b"{", b"NaN", b"\xff", b'{"id":1,"id":2}', b"[" * 4000):
            self.assertEqual(self.http(data)[1]["error"]["code"], -32700)
        for data in ([], {}, {"jsonrpc": "2.0", "method": "ping", "id": True}):
            self.assertEqual(self.http(data)[1]["error"]["code"], -32600)
        for name, args in (
            ("node_metrics", {"host": "absent"}),
            ("metrics_history", {"start": 0, "end": time.time()}),
            ("metrics_history", {"end": True}),
            ("cluster_overview", {"limit": "20"}),
            ("cluster_overview", {"limit": 101}),
            ("cluster_overview", {"token": MCP_TOKEN}),
        ):
            result = self.call(name, args)
            self.assertTrue(result["isError"])
            self.assertNotIn(MCP_TOKEN, json.dumps(result))
        with (
            patch.object(self.service, "history", side_effect=RuntimeError("private")),
            self.assertLogs("monitor.mcp.protocol") as logs,
        ):
            status, result = self.rpc("tools/call", {"name": "metrics_history"})
        self.assertEqual(status, 500)
        self.assertNotIn("private", str(result) + str(logs.output))
