"""Storage probes with representative smartctl JSON and no real disk access."""

import json
import subprocess
import unittest
from unittest.mock import patch

from _standalone import agent


class BlockDeviceTests(unittest.TestCase):
    def test_whole_disks_only_and_rates_use_linux_sector_units(self):
        rows = """8 0 sda 5 0 100 50 20 0 200 100 1 120 140
8 1 sda1 5 0 100 50 20 0 200 100 1 120 140
8 2 dm-0 5 0 100 50 20 0 200 100 1 120 140
8 3 loop0 5 0 100 50 20 0 200 100 1 120 140
8 4 md0 5 0 100 50 20 0 200 100 1 120 140
8 5 sdb unreadable 0 0 0 0 0 0 0 0 0 0
"""
        with (
            patch.object(agent, "read_text", return_value=rows),
            patch.object(
                agent.os, "listdir", return_value=["sda", "dm-0", "loop0", "md0", "sdb"]
            ),
        ):
            before = agent.block_counters()
        self.assertEqual(list(before), ["sda"])
        after = {"sda": (7, 0, 104, 60, 21, 0, 202, 103, 0, 245, 240)}
        result = agent.block_metrics(before, after, 0.25)
        self.assertEqual(result["disk_read_bytes_s"], 8192)
        self.assertEqual(result["disk_write_bytes_s"], 4096)
        self.assertEqual(
            result["block_devices"],
            [
                {
                    "name": "sda",
                    "read_bytes_s": 8192,
                    "write_bytes_s": 4096,
                    "read_iops": 8,
                    "write_iops": 4,
                    "read_latency_ms": 5,
                    "write_latency_ms": 3,
                    "busy_percent": 50,
                    "in_flight": 0,
                }
            ],
        )

    def test_missing_hotplug_reset_and_zero_activity_remain_distinct(self):
        baseline = {"sda": (10,) * 11}
        with patch.object(agent.os, "listdir", side_effect=OSError):
            self.assertIsNone(agent.block_counters())
        self.assertIsNone(agent.block_metrics(None, None, 1)["disk_read_bytes_s"])
        for start, end in (({}, baseline), (baseline, {"sda": (0,) * 11})):
            result = agent.block_metrics(start, end, 1)
            self.assertIsNone(result["disk_read_bytes_s"])
            self.assertIsNone(result["block_devices"][0]["busy_percent"])
        result = agent.block_metrics(baseline, baseline, 1)
        self.assertEqual(result["disk_read_bytes_s"], 0)
        self.assertIsNone(result["block_devices"][0]["read_latency_ms"])
        self.assertEqual(result["block_devices"][0]["busy_percent"], 0)
        self.assertIsNone(agent.block_metrics(baseline, {}, 1)["disk_write_bytes_s"])

    def test_totals_cover_more_devices_than_the_detail_limit(self):
        before = {"sd" + str(i): (0,) * 11 for i in range(130)}
        after = {name: (1,) * 11 for name in before}
        sample = agent.block_metrics(before, after, 1)
        self.assertEqual(sample["block_device_count"], 130)
        self.assertEqual(len(sample["block_devices"]), 128)
        self.assertEqual(sample["disk_read_iops"], 130)
        self.assertEqual(sample["disk_write_bytes_s"], 130 * 512)
        self.assertIsNone(agent.block_metrics(None, None, 1)["block_device_count"])

    def test_mount_type_and_inode_saturation(self):
        from types import SimpleNamespace

        info = SimpleNamespace(
            f_frsize=4096,
            f_blocks=100,
            f_bfree=50,
            f_bavail=45,
            f_files=1000,
            f_ffree=10,
        )
        with (
            patch.object(agent, "read_text", return_value="/dev/sda1 / ext4 rw 0 0"),
            patch.object(agent.os, "statvfs", return_value=info),
        ):
            disk = agent.disks()[0]
            self.assertEqual(disk["inode_percent"], 99)
            self.assertEqual(disk["fs_type"], "ext4")
            info.f_files = 0
            self.assertIsNone(agent.disks()[0]["inode_percent"])


class SmartTests(unittest.TestCase):
    def test_ata_raw_attributes_and_exit_bits_despite_nonzero_status(self):
        payload = {
            "device": {"protocol": "ATA"},
            "model_name": "Fixture SATA",
            "serial_number": "private-serial",
            "smart_status": {"passed": True},
            "power_on_time": {"hours": 0},
            "temperature": {"current": 49},
            "ata_smart_attributes": {
                "table": [
                    {"id": i, "raw": {"value": value, "string": "ignored"}}
                    for i, value in ((5, 0), (197, 9), (198, 2), (199, 1), (1, 777))
                ]
            },
        }
        row = agent.parse_smart("/dev/sda", payload, 0x4C)
        self.assertIs(row["passed"], False)
        self.assertEqual(row["read_status"], "partial")
        self.assertEqual(row["power_on_hours"], 0)
        self.assertEqual(row["reallocated_sectors"], 0)
        self.assertEqual(row["pending_sectors"], 9)
        self.assertEqual(row["uncorrectable_sectors"], 2)
        self.assertNotIn("private-serial", str(row))
        self.assertNotIn("ignored", str(row))
        for code in (1, 2, -9):
            with self.assertRaises(ValueError):
                agent.parse_smart("/dev/sda", payload, code)
        self.assertEqual(
            agent.parse_smart("/dev/sda", payload, 0x40)["read_status"], "ok"
        )

    def test_nvme_wear_can_exceed_100_and_missing_values_are_not_zero(self):
        payload = {
            "smart_status": {"passed": True},
            "nvme_smart_health_information_log": {
                "temperature": 42,
                "critical_warning": 0,
                "available_spare": 98,
                "percentage_used": 113,
                "available_spare_threshold": 10,
                "media_errors": 0,
                "unsafe_shutdowns": 4,
                "num_err_log_entries": 2**63,
                "power_cycles": True,
                "power_on_hours": "0",
            },
        }
        row = agent.parse_smart("/dev/nvme0n1", payload, 0)
        self.assertEqual(row["temperature_c"], 42)
        self.assertEqual(row["percentage_used"], 113)
        self.assertEqual(row["media_errors"], 0)
        self.assertEqual(row["critical_warning"], 0)
        self.assertIsNone(row["error_log_entries"])
        self.assertIsNone(row["power_cycles"])
        self.assertIsNone(row["power_on_hours"])
        self.assertNotIn("reallocated_sectors", row)
        self.assertEqual(
            agent.parse_smart("/dev/sda", {"untrusted": True}, 0)["read_status"],
            "unavailable",
        )

    def test_opt_in_restricted_devices_standby_and_budget(self):
        def result(code, data=b'{"smart_status":{"passed":true}}'):
            return subprocess.CompletedProcess([], code, data, b"private-stderr")

        with (
            patch.object(agent.shutil, "which", return_value="/usr/sbin/smartctl"),
            patch.object(
                agent.subprocess,
                "run",
                side_effect=[
                    result(3),
                    result(0),
                    result(2),
                    result(0, b"{"),
                    subprocess.TimeoutExpired("smartctl", 1),
                ],
            ) as run,
        ):
            self.assertEqual(agent.smart_data({}, []), ([], []))
            run.assert_not_called()
            devices = ["/dev/sda", "/dev/nvme0n1", "/dev/sdb", "/dev/sdc", "/dev/sdd"]
            rows, warnings = agent.smart_data({"smart": True, "devices": devices}, [])
            self.assertEqual(
                [r["read_status"] for r in rows],
                ["standby", "ok", "unavailable", "unavailable", "unavailable"],
            )
            self.assertNotIn("private-stderr", str(rows) + str(warnings))
            self.assertEqual(
                run.call_args_list[0].args[0],
                [
                    "/usr/sbin/smartctl",
                    "--json",
                    "--info",
                    "--health",
                    "--attributes",
                    "--nocheck",
                    "standby,3",
                    "/dev/sda",
                ],
            )
            self.assertNotIn("--nocheck", run.call_args_list[1].args[0])
            for call in run.call_args_list:
                self.assertLessEqual(call.kwargs["timeout"], 5)
                self.assertFalse(call.kwargs.get("shell", False))
        with (
            patch.object(agent.shutil, "which", return_value="smartctl"),
            patch.object(agent.time, "monotonic", side_effect=[10, 10.5, 12]),
            patch.object(agent.subprocess, "run", return_value=result(0)) as run,
        ):
            rows, _ = agent.smart_data(
                {"smart": True, "timeout": 1},
                [{"name": "sda"}, {"name": "nvme0n1"}, {"name": "other"}],
            )
            self.assertEqual(len(rows), 2)
            run.assert_called_once()
            self.assertEqual(run.call_args.kwargs["timeout"], 0.5)
            self.assertEqual(rows[1]["read_status"], "unavailable")

    def test_missing_smartctl_and_non_json_output_are_partial_failures(self):
        with (
            patch.object(
                agent,
                "system_data",
                return_value={"cpu_percent": 0, "block_devices": [{"name": "sda"}]},
            ),
            patch.object(agent, "gpu_data", return_value=([], [])),
            patch.object(agent.shutil, "which", return_value=None),
        ):
            result = agent.make_report(
                {"interval": 30, "host": "alpha", "storage": {"smart": True}}
            )
        self.assertIsNone(result["error"])
        self.assertEqual(result["system"]["cpu_percent"], 0)
        self.assertEqual(result["system"]["smart"][0]["read_status"], "unavailable")
        self.assertIn("smartctl", result["warnings"][0])
        json.dumps(result, allow_nan=False)
