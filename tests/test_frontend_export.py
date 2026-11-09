"""Standalone static export uses only receipt-verified public build inputs."""

import json
import tempfile
import unittest
from pathlib import Path

from monitor.config import parse_config

from project_tools.configure import generate
from project_tools.frontend import export_frontend


class FrontendExportTests(unittest.TestCase):
    def test_fixed_export_renders_brand_and_has_no_runtime_or_secret_dependencies(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "site"
            export_frontend(
                output,
                {"apiBaseUrl": "https://api.example/"},
                {"name": "Static <viewer>"},
            )
            page = (output / "index.html").read_text()
            self.assertNotIn("{{ui.", page)
            self.assertIn("Static &lt;viewer&gt;", page)
            self.assertIn("connect-src &#x27;self&#x27; https://api.example", page)
            self.assertIn('name="referrer" content="no-referrer"', page)
            self.assertNotIn("frame-ancestors", page)
            config = json.loads((output / "clusterlens-config.json").read_text())
            self.assertEqual(config["apiBaseUrl"], "https://api.example")
            self.assertFalse(config["allowBackendSwitch"])
            self.assertIn("frame-ancestors 'none'", (output / "_headers").read_text())
            self.assertTrue((output / "favicon.svg").is_file())
            self.assertFalse((output / "server.json").exists())
            self.assertFalse((output / "monitor.sqlite3").exists())

    def test_allowlisted_and_open_switching_have_explicit_different_connect_policies(
        self,
    ):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            export_frontend(
                root / "restricted",
                {
                    "apiBaseUrl": "https://a.example",
                    "allowBackendSwitch": True,
                    "allowedBackendUrls": ["https://a.example", "https://b.example"],
                },
            )
            restricted = (root / "restricted/_headers").read_text()
            self.assertIn(
                "connect-src 'self' https://a.example https://b.example;", restricted
            )
            self.assertNotIn(" http: https:", restricted)
            export_frontend(
                root / "locked",
                {
                    "apiBaseUrl": "https://a.example",
                    "allowedBackendUrls": ["https://a.example", "https://b.example"],
                },
            )
            self.assertNotIn(
                "https://b.example", (root / "locked/_headers").read_text()
            )
            export_frontend(root / "open", {"allowBackendSwitch": True})
            self.assertIn(
                "connect-src 'self' http: https:;", (root / "open/_headers").read_text()
            )

    def test_invalid_secret_config_and_existing_or_linked_outputs_are_never_published(
        self,
    ):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaises(ValueError):
                export_frontend(root / "secret", {"token": "not-a-real-secret"})
            self.assertFalse((root / "secret").exists())
            (root / "existing").mkdir()
            (root / "existing/keep").write_text("untouched")
            with self.assertRaises(ValueError):
                export_frontend(root / "existing")
            self.assertEqual((root / "existing/keep").read_text(), "untouched")
            (root / "link").symlink_to(root / "existing", target_is_directory=True)
            with self.assertRaises(ValueError):
                export_frontend(root / "link/new")
            self.assertFalse((root / "existing/new").exists())

    def test_cors_generation_preserves_tokens_and_explicitly_resets_origins(self):
        nodes = [{"name": "fixture", "address": "192.0.2.1", "groups": []}]
        with tempfile.TemporaryDirectory() as temporary:
            first = generate(
                temporary,
                nodes,
                "http://127.0.0.1:8080/api/node/report",
                cors_origins=["https://dashboard.example"],
            )
            second = generate(temporary, nodes, "http://127.0.0.1:8080/api/node/report")
            self.assertEqual(second, first)
            third = generate(
                temporary,
                nodes,
                "http://127.0.0.1:8080/api/node/report",
                cors_origins=[],
            )
            self.assertEqual(third["viewer_token"], first["viewer_token"])
            self.assertEqual(third["hosts"], first["hosts"])
            self.assertEqual(third["cors_origins"], [])
            for invalid in (
                "*",
                ["*"],
                ["null"],
                ["https://user:secret@example.com"],
                None,
            ):
                bad = {**third, "cors_origins": invalid}
                with (
                    self.subTest(invalid=invalid),
                    self.assertRaises(ValueError) as caught,
                ):
                    parse_config(bad)
                self.assertNotIn("secret", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
