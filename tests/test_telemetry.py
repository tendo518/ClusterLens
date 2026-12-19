"""Node settings, collected fields, API views, and history agree end to end."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from _reporter import remote_probe
from monitor.config import load_config
from monitor.exports import history_csv
from monitor.schemas import Report, StorageConfig
from monitor.service import MonitoringService
from monitor.store import Store

from project_tools.configure import generate

URL = "http://127.0.0.1:8080/api/node/report"
NODE = {
    "name": "alpha",
    "address": "192.0.2.1",
    "auth": "hmac-sha256",
    "gpu": {"provider": "nvml", "processes": "none"},
    "storage": {"smart": True, "devices": ["/dev/nvme0n1", "/dev/sda"]},
}


def payload():
    return {
        "version": 1,
        "host": "alpha",
        "collected_at": 1000,
        "interval": 30,
        "report_id": "00000000-0000-0000-0000-000000000001",
        "system": {
            "disk_read_bytes_s": 0,
            "disk_write_bytes_s": 4096,
            "disks": [
                {
                    "mount": "/",
                    "fs_type": "ext4",
                    "percent": 35,
                    "total_bytes": 100,
                    "available_bytes": 60,
                    "used_bytes": 30,
                    "inode_percent": 93,
                    "inodes_total": 100,
                    "inodes_free": 7,
                }
            ],
            "block_devices": [
                {
                    "name": "sda",
                    "read_iops": 0,
                    "write_iops": 8,
                    "busy_percent": 50,
                    "write_latency_ms": 1.5,
                }
            ],
            "smart": [
                remote_probe.parse_smart(
                    "/dev/nvme0n1",
                    {
                        "smart_status": {"passed": True},
                        "nvme_smart_health_information_log": {
                            "temperature": 70,
                            "critical_warning": 1,
                            "percentage_used": 101,
                            "media_errors": 2,
                            "available_spare": 8,
                            "available_spare_threshold": 10,
                        },
                        "serial_number": "untrusted-serial",
                    },
                    0,
                ),
                remote_probe.parse_smart(
                    "/dev/sda",
                    {
                        "smart_status": {"passed": False},
                        "ata_smart_attributes": {
                            "table": [{"id": 197, "raw": {"value": 1}}]
                        },
                    },
                    8,
                ),
            ],
        },
        "gpu_provider": "nvml",
        "gpus": [
            {
                "index": 0,
                "name": "Example",
                "uuid": "GPU-example",
                "processes_available": False,
                "processes": [],
                "utilization": 0,
                "memory_used_mb": 64,
                "memory_total_mb": 128,
                "nvml": {
                    "memory_utilization_percent": 55,
                    "performance_state": 0,
                    "ecc_dbe_volatile": 1,
                },
            }
        ],
    }


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = generate(self.root, [NODE], URL, mcp=True)
        self.key = remote_probe.load_reporter_config(self.root / "agents/alpha.json")
        _, hosts, keys = load_config(self.root / "server.json")
        self.store = Store(self.root / "db")
        self.service = MonitoringService(hosts, self.store, credentials=keys)

    def ingest(self, report):
        data = json.dumps(report).encode()
        header = remote_probe.report_authorization(self.key, data)
        return self.service.ingest(
            data, header, now=report["collected_at"], path="/api/node/report"
        )

    def test_two_config_validators_and_private_output_agree(self):
        for config in [
            {},
            {"smart": False},
            {"smart": True},
            {"smart": True, "source": "system"},
            {
                "smart": True,
                "timeout": 20,
                "devices": ["/dev/sda", "/dev/nvme5", "/dev/nvme12n1"],
            },
        ]:
            self.assertEqual(
                remote_probe.validate_storage_config(config),
                StorageConfig.model_validate(config).model_dump(),
            )
        self.assertEqual(
            self.key["storage"], {**NODE["storage"], "timeout": 5, "source": "smartctl"}
        )
        self.assertNotIn("storage", self.config["hosts"][0])
        self.assertNotIn("gpu", self.config["hosts"][0])
        before = (self.root / "server.json").read_bytes()
        for bad in [
            None,
            [],
            "smart",
            {"smart": 1},
            {"smart": None},
            {"smart": True, "source": "auto"},
            {"timeout": True},
            {"timeout": 0},
            {"timeout": 21},
            {"devices": ["/dev/sda"]},
            {"smart": True, "devices": ["/dev/sda"] * 2},
            {"smart": True, "devices": [f"/dev/nvme{i}" for i in range(33)]},
            {"smart": True, "command": "sudo smartctl"},
            *(
                {"smart": True, "devices": [d]}
                for d in (
                    "--all",
                    "/dev/sda1",
                    "/dev/sda\n",
                    "/dev/nvme0n1p1",
                    "/dev/../../etc/passwd",
                    "/dev/sda;id",
                    1,
                    {},
                )
            ),
        ]:
            for validate in (
                remote_probe.validate_storage_config,
                StorageConfig.model_validate,
            ):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    validate(bad)
            with self.assertRaises(ValueError):
                generate(self.root, [{**NODE, "storage": bad}], URL)
        self.assertEqual(before, (self.root / "server.json").read_bytes())

    def test_real_signature_status_alerts_null_offline_and_storage_aggregation(self):
        self.assertTrue(self.ingest(payload())["accepted"])
        snapshot = self.store.latest()["alpha"]
        self.assertEqual(snapshot["status"], "warning")
        self.assertNotIn("untrusted-serial", str(snapshot))
        warnings = " ".join(snapshot["warnings"])
        for key in (
            "inode",
            "/dev/sda",
            "温度 70",
            "寿命已用 101%",
            "介质错误",
            "健康检查失败",
            "待处理扇区",
            "备用空间",
            "ECC",
        ):
            self.assertIn(key, warnings)
        detail = self.service.node_metrics("alpha")
        self.assertEqual(detail["alerts"], snapshot["warnings"])
        self.assertIsNone(detail["gpus"][0]["process_count"])
        self.assertEqual(detail["gpus"][0]["nvml"]["memory_utilization_percent"], 55)
        self.assertEqual(detail["system"]["smart"][0]["media_errors"], 2)
        self.service.tick(1101)
        self.assertEqual(self.service.node_metrics("alpha")["system"], {})
        data = self.service.history(1000, 1120, "alpha", now=1120)
        self.assertEqual(data["aggregate"]["samples"], 2)
        self.assertEqual(data["aggregate"]["avg_disk_read_bytes_s"], 0)
        self.assertEqual(data["aggregate"]["avg_disk_write_iops"], 8)
        self.assertEqual(data["aggregate"]["peak_disk_temperature_c"], 70)
        self.assertEqual(data["aggregate"]["peak_disk_busy_percent"], 50)
        self.assertEqual(data["aggregate"]["avg_gpu"], 0)
        self.assertEqual(data["aggregate"]["avg_gpu_memory"], 50)
        self.assertEqual(
            [p["disk_write_bytes_s"] for p in data["points"]], [4096, None, None, None]
        )
        self.assertIn("磁盘平均读取", history_csv(data, storage=True).decode())
        self.assertNotIn("磁盘平均读取", history_csv(data).decode())
        self.store.prune(1)
        with self.store.connection() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM storage_samples").fetchone()[0], 0
            )

    def test_storage_and_sample_rollback_together_and_no_stale_on_same_timestamp(self):
        self.ingest(payload())
        snapshot = self.store.latest()["alpha"]
        with self.assertRaises(ValueError):
            self.store.record(
                {**snapshot, "warnings": [float("nan")], "checked_at": 1030},
                interval=30,
            )
        with self.store.connection() as db:
            for table in ("samples", "storage_samples"):
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0], 1
                )
        self.store.record({**snapshot, "status": "offline"}, interval=30)
        self.assertIsNone(
            self.service.history(1000, 1030, now=1030)["aggregate"][
                "peak_disk_temperature_c"
            ]
        )

    def test_malformed_numbers_duplicate_devices_and_wrong_sources_are_rejected(self):
        original = payload()
        for field, key, value in [
            ("smart", "passed", 1),
            ("smart", "temperature_c", True),
            ("smart", "percentage_used", 256),
            ("smart", "media_errors", 2**53),
            ("smart", "read_status", "standby"),
            ("smart", "device", "/dev/unknown"),
            ("block_devices", "busy_percent", 101),
            ("block_devices", "write_latency_ms", float("nan")),
            ("block_devices", "read_iops", "0"),
            ("disks", "inodes_free", 101),
            ("disks", "inode_percent", -1),
            ("nvml", "performance_state", 16),
            ("nvml", "ecc_dbe_volatile", 0.5),
            ("nvml", "sm_clock_mhz", float("inf")),
            ("nvml", "memory_utilization_percent", 101),
        ]:
            report = copy.deepcopy(original)
            obj = (
                report["gpus"][0]["nvml"]
                if field == "nvml"
                else report["system"][field][0]
            )
            obj[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                Report.model_validate(report)
        for field in ("block_devices", "smart"):
            report = copy.deepcopy(original)
            report["system"][field] *= 2
            with self.assertRaises(ValueError):
                Report.model_validate(report)
        for provider in ("nvidia-smi", "dcgm", None):
            with self.assertRaisesRegex(ValueError, "NVML"):
                Report.model_validate({**original, "gpu_provider": provider})
