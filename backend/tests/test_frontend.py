"""Strict public connection configuration and real-socket viewer-only CORS."""

import json
import unittest
from unittest.mock import patch

from monitor.frontend import DEFAULT_FRONTEND, origin, origins, parse_frontend
from monitor.server import MonitorServer
from test_api_contract import VIEWER, LoopbackCase

FRONTEND = "https://dashboard.example.com"


class FrontendConfigTests(unittest.TestCase):
    def test_origin_normalization_and_no_secret_echo(self):
        for value, expected in (
            ("HTTPS://EXAMPLE.COM:443/", "https://example.com"),
            ("http://localhost:8080", "http://localhost:8080"),
            ("http://[::1]:80/", "http://[::1]"),
        ):
            self.assertEqual(origin(value), expected)
        for value in (
            None,
            1,
            "*",
            "null",
            "file:///tmp/a",
            "https://u:secret@example.com",
            "https://@example.com",
            "https://a/api",
            "https://a?token=secret",
            "https://a#secret",
            "https://a/\\b",
            "https://a\n",
            "https://a:0",
            "https://a:65536",
            "https://*.example.com",
            "http://127.1",
            "http://2130706433",
            "http://0177.0.0.1",
            "http://0x7f000001",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError) as caught:
                origin(value)
            self.assertNotIn("secret", str(caught.exception))

    def test_public_configuration_strict_keys_types_and_allowlist(self):
        self.assertEqual(parse_frontend({}), DEFAULT_FRONTEND)
        config = parse_frontend(
            {
                "apiBaseUrl": "https://A/",
                "allowBackendSwitch": True,
                "allowedBackendUrls": ["https://a", "https://a/", "https://b"],
            }
        )
        self.assertEqual(config["allowedBackendUrls"], ["https://a", "https://b"])
        for value in (
            [],
            {"token": "secret"},
            {"version": True},
            {"version": 1.0},
            {"apiBaseUrl": None},
            {"allowBackendSwitch": 1},
            {"allowedBackendUrls": "*"},
            {"allowedBackendUrls": ["https://a"]},
            {"allowedBackendUrls": ["https://a"] * 33},
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_frontend(value)
        self.assertEqual(origins(["https://A/", "https://a"]), ["https://a"])


class ViewerCORSTests(LoopbackCase):
    def setUp(self):
        with patch(
            "test_api_contract.MonitorServer",
            side_effect=lambda *args, **kwargs: MonitorServer(
                *args, **kwargs, cors_origins=[FRONTEND]
            ),
        ):
            super().setUp()

    def preflight(
        self,
        path="/api/overview",
        method="GET",
        headers="authorization",
        source=FRONTEND,
    ):
        return self.request(
            "OPTIONS",
            path,
            headers={
                "Origin": source,
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": headers,
            },
        )

    def test_preflight_is_public_exact_origin_read_only_no_cookies(self):
        for path in (
            "/api/overview",
            "/api/history",
            "/api/export.csv",
            "/api/runtime",
        ):
            status, headers, _ = self.preflight(path)
            self.assertEqual(status, 200)
            self.assertEqual(headers["access-control-allow-origin"], FRONTEND)
            self.assertIn("Origin", headers["vary"])
            self.assertNotIn("access-control-allow-credentials", headers)
            self.assertNotIn("POST", headers["access-control-allow-methods"])
        for source in (
            "null",
            "https://other.example.com",
            FRONTEND + ".evil",
            "http://dashboard.example.com",
        ):
            status, headers, _ = self.preflight(source=source)
            self.assertEqual(status, 400)
            self.assertNotIn("access-control-allow-origin", headers)
        for method, field in (("POST", "authorization"), ("GET", "x-secret")):
            self.assertEqual(self.preflight(method=method, headers=field)[0], 400)

    def test_cors_never_replaces_bearer_auth_and_401_is_readable(self):
        for token, expected in ((None, 401), ("wrong", 401), (VIEWER, 200)):
            fields = {"Origin": FRONTEND}
            if token:
                fields["Authorization"] = "Bearer " + token
            status, headers, body = self.request("GET", "/api/overview", headers=fields)
            self.assertEqual(status, expected)
            self.assertEqual(headers["access-control-allow-origin"], FRONTEND)
            self.assertNotIn("set-cookie", headers)
            if expected == 401:
                self.assertNotIn(b"hosts", body)
        self.assertEqual(self.get("/api/overview")[0], 200)

    def test_no_cors_on_node_ingestion_static_health_or_raw_aliases(self):
        for path in (
            "/api/node/report",
            "/api/agent/report",
            "/healthz",
            "/",
            "/app.js",
            "/api/%6fverview",
            "/api/overview/",
            "/api/missing",
        ):
            status, headers, _ = self.preflight(path)
            self.assertNotIn("access-control-allow-origin", headers, (path, status))
        for source in ("https://other.example.com", "null"):
            status, headers, _ = self.request(
                "GET",
                "/api/overview",
                headers={"Origin": source, "Authorization": "Bearer " + VIEWER},
            )
            self.assertEqual(status, 200)  # CORS is browser policy, not authorization.
            self.assertNotIn("access-control-allow-origin", headers)

    def test_internal_errors_keep_cors_headers_without_exposing_details(self):
        with (
            patch.object(
                self.service,
                "overview",
                side_effect=RuntimeError("fixture-private-detail"),
            ),
            self.assertLogs("monitor.api.app", level="ERROR"),
        ):
            status, headers, body = self.request(
                "GET",
                "/api/overview",
                headers={"Origin": FRONTEND, "Authorization": "Bearer " + VIEWER},
            )
        self.assertEqual(status, 500)
        self.assertEqual(headers["access-control-allow-origin"], FRONTEND)
        self.assertNotIn(b"fixture-private-detail", body)
        self.assertNotIn(VIEWER.encode(), body)

    def test_bundled_frontend_configuration_contains_no_credentials(self):
        status, headers, body = self.get("/clusterlens-config.json", token=None)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), DEFAULT_FRONTEND)
        self.assertNotIn(VIEWER.encode(), body)
        self.assertEqual(headers["cache-control"], "no-store")


class DefaultCORSTests(LoopbackCase):
    def test_cross_origin_is_disabled_by_default(self):
        status, headers, _ = self.request(
            "OPTIONS",
            "/api/overview",
            headers={
                "Origin": FRONTEND,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        self.assertEqual(status, 405)
        self.assertNotIn("access-control-allow-origin", headers)


if __name__ == "__main__":
    unittest.main()
