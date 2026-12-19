"""Permission-free health sources must never silently probe a raw device."""

import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from _standalone import agent


class LinuxHealthTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.base = Path(self.directory.name)
        self.stamp = int(time.time())
        self.record = (
            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.stamp))
            + ";\t5;100;0;\t9;100;124;\t12;98;22;\t194;70;65566;\t197;98;1;\t199;99;0;"
        )
        self.settings = {"smart": True, "source": "system", "devices": ["/dev/sda"]}

    def test_ata_id_only_used_to_match_a_unique_trusted_recent_log(self):
        file = self.base / "attrlog.DEVICE-PRIVATE-SERIAL.ata.csv"
        file.write_text("earlier;data\n" + self.record + "\npartial")
        file.chmod(0o644)
        trusted = SimpleNamespace(
            st_uid=0, st_mode=file.stat().st_mode, st_size=file.stat().st_size
        )
        response = subprocess.CompletedProcess(
            [], 0, b"ID_SERIAL_SHORT=PRIVATE-SERIAL\n"
        )
        with (
            patch.object(agent, "SMART_LOG_DIR", self.base),
            patch.object(agent.os, "fstat", return_value=trusted),
            patch.object(agent.subprocess, "run", return_value=response) as run,
            patch.object(agent.shutil, "which", side_effect=AssertionError),
        ):
            values, warnings = agent.smart_data(self.settings, [])
            self.assertEqual(warnings, [])
            self.assertEqual(
                values,
                [
                    {
                        "device": "/dev/sda",
                        "source": "smartd",
                        "protocol": "ATA",
                        "observed_at": self.stamp,
                        "read_status": "ok",
                        "temperature_c": 30,
                        "reallocated_sectors": 0,
                        "pending_sectors": 1,
                        "power_on_hours": 124,
                        "power_cycles": 22,
                        "crc_errors": 0,
                    }
                ],
            )
            self.assertNotIn("SERIAL", json.dumps(values))
            self.assertEqual(
                run.call_args.args[0],
                ["udevadm", "info", "--query=property", "--name=/dev/sda"],
            )
            trusted.st_uid = 1
            self.assertEqual(
                agent.smart_data(self.settings, [])[0][0]["read_status"], "unavailable"
            )
            trusted.st_uid = 0
            (self.base / "attrlog.other-PRIVATE-SERIAL.ata.csv").write_text(
                self.record + "\n"
            )
            self.assertEqual(
                agent.smart_data(self.settings, [])[0][0]["read_status"], "unavailable"
            )

    def test_stale_future_or_ambiguous_values_are_unavailable(self):
        for line, now in (
            (self.record, self.stamp + 4501),
            (self.record, self.stamp - 61),
            (self.record + "5;100;1;", self.stamp),
            (self.record + "9;13;", self.stamp),
            ("malformed", self.stamp),
        ):
            with self.assertRaises(ValueError):
                agent.parse_smartd_record("/dev/sda", line, now)

    def test_nvme_uses_only_its_own_composite_sensor(self):
        sensor = self.base / "nvme0n1/device/hwmon2"
        sensor.mkdir(parents=True)
        (sensor / "name").write_text("nvme\n")
        (sensor / "temp1_input").write_text("31800\n")
        (sensor / "temp2_input").write_text("45000\n")
        with (
            patch.object(agent, "SYS_BLOCK", self.base),
            patch.object(agent.subprocess, "run", side_effect=AssertionError),
        ):
            values, _ = agent.smart_data(
                {**self.settings, "devices": ["/dev/nvme0n1", "/dev/nvme1n1"]}, []
            )
            self.assertEqual(values[0]["source"], "hwmon")
            self.assertEqual(values[0]["temperature_c"], 32)
            self.assertNotIn("passed", values[0])
            self.assertEqual(values[1]["read_status"], "unavailable")
            (sensor / "name").write_text("unrelated\n")
            with self.assertRaises(ValueError):
                agent.linux_health("/dev/nvme0n1", 2)
