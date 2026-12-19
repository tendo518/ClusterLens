"""Node reporter conformance uses only the standard library, not the center venv."""

import ast
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _standalone import PROJECT, REPORTER, agent


class StandaloneTests(unittest.TestCase):
    def test_oversized_processes_preserve_storage_and_device_measurements(self):
        for rows in ([{"pid": 1}] * 4097, [{"pid": 1, "name": "测" * 800}] * 512):
            report = {
                "system": {"disk_read_bytes_s": 0},
                "gpus": [
                    {"index": 0, "power_w": 30, "processes": rows},
                    {"index": 1, "power_w": 0, "processes": []},
                ],
            }
            encoded = agent.encode_report(report)
            self.assertLessEqual(len(encoded), 1024**2)
            payload = json.loads(encoded)
            self.assertEqual(payload["system"], report["system"])
            self.assertEqual(payload["gpus"][0]["power_w"], 30)
            self.assertFalse(payload["gpus"][0]["processes_available"])
            self.assertEqual(payload["gpus"][0]["processes"], [])
            self.assertEqual(payload["gpus"][1], report["gpus"][1])
            self.assertTrue(payload["warnings"])
            self.assertIs(report["gpus"][0]["processes"], rows)
        with self.assertRaises(ValueError):
            agent.encode_report({"body": "x" * 1024**2})

    def test_source_targets_python36_and_imports_only_standard_library(self):
        tree = ast.parse(REPORTER.read_text(), feature_version=(3, 6))
        for node in ast.walk(tree):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            for name in names:
                self.assertIn(name.split(".")[0], sys.stdlib_module_names)
        self.assertNotIn("monitor", sys.modules)
        self.assertNotIn("pydantic", sys.modules)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "reporter.py"
            path.write_bytes(REPORTER.read_bytes())
            result = subprocess.run(
                [sys.executable, "-B", "-S", str(path), "--help"],
                cwd=temporary,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Node Reporter", result.stdout)
            self.assertNotIn("agent", result.stdout.lower())

    def test_source_and_isolated_single_file_have_the_same_config_check(self):
        fixture = PROJECT / "contracts/agent-config-v1.json"
        source = PROJECT / "node_reporter/python/reporter.py"
        with tempfile.TemporaryDirectory() as temporary:
            script = Path(temporary) / "agent.py"
            script.write_bytes(REPORTER.read_bytes())
            config = Path(temporary) / "node.json"
            config.write_bytes(fixture.read_bytes())
            for flags in ([str(source)], ["-I", str(script)]):
                with self.subTest(flags=flags):
                    result = subprocess.run(
                        [
                            sys.executable,
                            "-B",
                            "-S",
                            *flags,
                            "--check-config",
                            config.name,
                        ],
                        cwd=temporary,
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    self.assertEqual(result.stdout.strip(), "节点上报配置有效")
                    self.assertEqual(result.stderr, "")
            self.assertEqual(set(Path(temporary).iterdir()), {script, config})

    def test_conflicting_modes_fail_before_collecting_or_sending(self):
        for options in (
            ["--loop"],
            ["--loop", "--check-config", "node.json"],
            ["--config", "node.json", "--check-config", "node.json"],
            ["--nvml-probe", "none", "--config", "node.json"],
        ):
            with (
                self.subTest(options=options),
                patch.object(sys, "argv", ["agent.py"] + options),
                patch.object(sys, "stderr"),
                patch.object(agent, "load_reporter_config", side_effect=AssertionError),
                patch.object(agent, "read_nvml", side_effect=AssertionError),
                patch.object(agent, "collect", side_effect=AssertionError),
                self.assertRaises(SystemExit) as error,
            ):
                agent.main()
            self.assertEqual(error.exception.code, 2)

    def test_snapshot_accepts_only_public_probe_options(self):
        with patch.object(agent, "collect", return_value={"system": {}}) as collect:
            settings = {
                "gpu": {"provider": "nvml"},
                "interval": 45,
                "storage": {"smart": True, "source": "system"},
            }
            self.assertEqual(
                agent.local_snapshot(io.BytesIO(json.dumps(settings).encode())),
                {"system": {}},
            )
            self.assertEqual(collect.call_args.kwargs["gpu"]["provider"], "nvml")
            self.assertEqual(collect.call_args.kwargs["storage"]["source"], "system")
            for bad in (
                {"url": "https://example.com/"},
                {"token": "private"},
                {"interval": True},
                {"gpu": None},
                {"storage": {"command": "not allowed"}},
            ):
                with self.assertRaises(ValueError):
                    agent.local_snapshot(io.BytesIO(json.dumps(bad).encode()))
            with self.assertRaises(ValueError):
                agent.local_snapshot(io.BytesIO(b" " * 16385))
            collect.assert_called_once()

    def test_loop_retries_failures_and_skips_missed_ticks(self):
        config = {"interval": 5}
        with (
            patch.object(agent.signal, "signal"),
            patch.object(agent, "report_once", side_effect=[False, True]) as send,
            patch.object(agent.time, "monotonic", side_effect=[0, 12, 15, 16]),
            patch.object(
                agent.time, "sleep", side_effect=[None, KeyboardInterrupt]
            ) as sleep,
        ):
            self.assertEqual(agent.report_loop(config), 0)
        self.assertEqual(send.call_count, 2)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [3, 4])

    def test_invalid_configuration_reports_reporter_terminology_without_credentials(
        self,
    ):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "node.json"
            path.write_text(json.dumps({"version": True, "token": "private-token"}))
            result = subprocess.run(
                [sys.executable, "-B", "-S", str(REPORTER), "--config", str(path)],
                cwd=temporary,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("节点上报配置", result.stderr)
            self.assertNotIn("private-token", result.stderr)
            self.assertNotIn("agent", result.stderr.lower())

    def test_config_fixture_and_strict_versions(self):
        fixture = json.loads((PROJECT / "contracts/agent-config-v1.json").read_text())
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "agent.json"
            path.write_text(json.dumps(fixture))
            self.assertEqual(
                agent.load_reporter_config(path),
                {**fixture, "gpu": {"provider": "nvidia-smi"}},
            )
            for version in (True, False, "1", 1.0, 0, 2, None):
                path.write_text(json.dumps({**fixture, "version": version}))
                with self.subTest(version=version), self.assertRaises(ValueError):
                    agent.load_reporter_config(path)

    def test_canonical_and_legacy_report_urls_are_valid_without_accepting_aliases(self):
        fixture = json.loads((PROJECT / "contracts/agent-config-v1.json").read_text())
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "node.json"
            for endpoint in ("/api/node/report", "/api/agent/report"):
                url = "https://example.org" + endpoint
                path.write_text(json.dumps({**fixture, "url": url}))
                self.assertEqual(agent.load_reporter_config(path)["url"], url)
                for invalid in (
                    url + "/",
                    url + "?token=secret",
                    url.replace("/api/", "/%61pi/"),
                ):
                    path.write_text(json.dumps({**fixture, "url": invalid}))
                    with self.subTest(url=invalid), self.assertRaises(ValueError):
                        agent.load_reporter_config(path)

    def test_success_and_failure_reports_keep_v1_null_units_and_identity(self):
        config = json.loads((PROJECT / "contracts/agent-config-v1.json").read_text())
        fixture = json.loads((PROJECT / "contracts/report-v1.json").read_text())
        data = {key: fixture[key] for key in ("system", "gpus", "warnings")}
        with (
            patch.object(agent, "collect", return_value=data),
            patch.object(agent.time, "time", return_value=fixture["collected_at"]),
        ):
            result = agent.make_report(config)
        self.assertIs(type(result["version"]), int)
        self.assertEqual(result["version"], 1)
        self.assertEqual(result["host"], config["host"])
        self.assertEqual(result["gpu_provider"], "nvidia-smi")
        self.assertEqual(result["gpus"][0]["memory_used_mb"], 128)
        self.assertIsNone(result["system"]["memory_percent"])
        self.assertIsNone(result["gpus"][0]["utilization"])
        self.assertNotIn("token", result)
        with patch.object(
            agent, "collect", side_effect=OSError("fixture collection failure")
        ):
            failed = agent.make_report(config)
        self.assertEqual(failed["system"], {})
        self.assertEqual(failed["gpus"], [])
        self.assertEqual(failed["error"], "fixture collection failure")
        self.assertEqual(failed["gpu_provider"], "nvidia-smi")

    def test_sender_disables_proxies_redirects_and_keeps_tls_verification(self):
        # Behavioral redirect/error/size tests live in cross-component tests too.
        config = json.loads((PROJECT / "contracts/agent-config-v1.json").read_text())
        response = unittest.mock.MagicMock()
        response.__enter__.return_value.status = 200
        response.__enter__.return_value.read.return_value = b'{"accepted":true}'
        opener = unittest.mock.Mock()
        opener.open.return_value = response
        with (
            patch.object(agent, "build_opener", return_value=opener) as build,
            patch.object(
                agent.ssl,
                "create_default_context",
                wraps=agent.ssl.create_default_context,
            ) as tls,
        ):
            self.assertEqual(
                agent.send_report(config, {"version": 1}), {"accepted": True}
            )
        tls.assert_called_once_with(cafile=None)
        self.assertEqual(build.call_args.args[0].proxies, {})
        self.assertIsInstance(build.call_args.args[2], agent.NoRedirect)
        self.assertIsNone(
            build.call_args.args[2].redirect_request(
                None, None, 302, "", {}, "https://example.org/"
            )
        )
        request = opener.open.call_args.args[0]
        self.assertEqual(
            request.get_header("Authorization"), "Bearer " + config["token"]
        )
        self.assertEqual(opener.open.call_args.kwargs["timeout"], 8)


if __name__ == "__main__":
    unittest.main()
