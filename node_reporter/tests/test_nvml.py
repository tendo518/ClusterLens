"""Simulate the native NVML boundary, without a driver, a GPU or external commands."""

import json
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from _standalone import REPORTER, agent


def scalar(value):
    def fill(*args):
        args[-1]._obj.value = value
        return 0

    return Mock(side_effect=fill)


def label(value):
    def fill(*args):
        args[-2].value = value
        return 0

    return Mock(side_effect=fill)


def process_records(*rows):
    def fill(_device, count, data):
        capacity = count._obj.value
        count._obj.value = len(rows)
        if capacity < len(rows):
            return 7
        for index, (pid, used) in enumerate(rows):
            data[index].pid, data[index].used = pid, used
        return 0

    return Mock(side_effect=fill)


def fixture():
    def util(device, result):
        result._obj.gpu = 0
        result._obj.memory = 40
        return 0

    def memory(device, result):
        result._obj.used = 128 * 1024**2
        result._obj.total = 1024**3
        return 0

    return SimpleNamespace(
        nvmlInit_v2=Mock(return_value=0),
        nvmlShutdown=Mock(return_value=0),
        nvmlSystemGetDriverVersion=label(b"535.1"),
        nvmlSystemGetProcessName=label(b"worker"),
        nvmlDeviceGetCount_v2=scalar(1),
        nvmlDeviceGetHandleByIndex_v2=scalar(12345),
        nvmlDeviceGetName=label(b"NVIDIA Fixture"),
        nvmlDeviceGetUUID=label(b"GPU-fixture"),
        nvmlDeviceGetMinorNumber=scalar(2),
        nvmlDeviceGetTemperature=scalar(69),
        nvmlDeviceGetUtilizationRates=Mock(side_effect=util),
        nvmlDeviceGetMemoryInfo=Mock(side_effect=memory),
        nvmlDeviceGetPowerUsage=scalar(20125),
        nvmlDeviceGetPowerManagementLimit=scalar(150000),
        nvmlDeviceGetFanSpeed=Mock(return_value=3),
        nvmlDeviceGetPerformanceState=scalar(0),
        nvmlDeviceGetPcieThroughput=scalar(1024),
        nvmlDeviceGetClockInfo=scalar(1200),
        nvmlDeviceGetTotalEccErrors=scalar(0),
        nvmlDeviceGetComputeRunningProcesses_v3=process_records(
            (77, 1048576), (88, 2**64 - 1)
        ),
        nvmlDeviceGetGraphicsRunningProcesses_v3=process_records((77, 1048576)),
    )


class NvmlTests(unittest.TestCase):
    def test_native_calls_units_optional_fields_and_process_merge(self):
        library = fixture()
        with patch.object(agent, "process_user", return_value="test"):
            gpus, warnings = agent.read_nvml("nvml", library)
        self.assertFalse(warnings)
        library.nvmlShutdown.assert_called_once_with()
        gpu = gpus[0]
        self.assertEqual(gpu["uuid"], "GPU-fixture")
        self.assertEqual(gpu["index"], 2)
        self.assertEqual(gpu["memory_total_mb"], 1024)
        self.assertEqual(gpu["memory_used_mb"], 128)
        self.assertEqual(gpu["memory_percent"], 12.5)
        self.assertEqual(gpu["power_w"], 20.125)
        self.assertEqual(gpu["power_limit_w"], 150)
        self.assertIsNone(gpu["fan_percent"])
        self.assertEqual(gpu["utilization"], 0)
        self.assertEqual(gpu["nvml"]["memory_utilization_percent"], 40)
        self.assertEqual(gpu["nvml"]["sm_clock_mhz"], 1200)
        self.assertEqual(gpu["nvml"]["performance_state"], 0)
        self.assertEqual(gpu["nvml"]["pcie_rx_kb_s"], 1024)
        self.assertEqual(gpu["nvml"]["ecc_dbe_volatile"], 0)
        self.assertIsNone(gpu["nvml"]["pcie_link_width"])
        self.assertEqual(
            gpu["processes"],
            [
                {
                    "pid": 77,
                    "user": "test",
                    "type": "C+G",
                    "memory_mb": 1,
                    "name": "worker",
                },
                {
                    "pid": 88,
                    "user": "test",
                    "type": "C",
                    "memory_mb": None,
                    "name": "worker",
                },
            ],
        )
        self.assertTrue(gpu["processes_available"])

    def test_unavailable_devices_processes_and_sentinel_counters(self):
        library = fixture()
        library.nvmlDeviceGetCount_v2 = scalar(2)
        library.nvmlDeviceGetHandleByIndex_v2.side_effect = [3, 0]
        # A success status with an empty handle is also invalid.
        gpus, warnings = agent.read_nvml("nvml", library)
        self.assertEqual(gpus, [])
        self.assertTrue(warnings)
        library = fixture()
        library.nvmlDeviceGetTotalEccErrors = scalar(2**64 - 1)
        library.nvmlDeviceGetPerformanceState = scalar(32)
        library.nvmlDeviceGetUtilizationRates = Mock(return_value=3)
        library.nvmlDeviceGetComputeRunningProcesses_v3 = Mock(return_value=4)
        gpus, warnings = agent.read_nvml("nvml", library)
        self.assertTrue(warnings)
        self.assertIsNone(gpus[0]["nvml"]["ecc_dbe_volatile"])
        self.assertIsNone(gpus[0]["nvml"]["performance_state"])
        self.assertIsNone(gpus[0]["utilization"])
        self.assertFalse(gpus[0]["processes_available"])
        self.assertEqual(gpus[0]["processes"], [])
        library.nvmlDeviceGetComputeRunningProcesses_v3.reset_mock()
        gpus, warnings = agent.read_nvml("none", library)
        library.nvmlDeviceGetComputeRunningProcesses_v3.assert_not_called()
        self.assertFalse(gpus[0]["processes_available"])
        self.assertEqual(warnings, [])

    def test_legacy_abi_growth_and_unreasonable_count(self):
        library = fixture()
        del library.nvmlDeviceGetComputeRunningProcesses_v3
        library.nvmlDeviceGetComputeRunningProcesses = process_records(
            *[(pid, 0) for pid in range(100, 150)]
        )
        with patch.object(agent, "process_user", return_value=None):
            gpu = agent.read_nvml("nvml", library)[0][0]
        self.assertEqual(len(gpu["processes"]), 51)
        self.assertEqual(library.nvmlDeviceGetComputeRunningProcesses.call_count, 2)
        library.nvmlDeviceGetCount_v2 = scalar(129)
        with self.assertRaises(OSError):
            agent.read_nvml("none", library)
        self.assertEqual(library.nvmlShutdown.call_count, 2)

    def test_duplicate_identity_rejected_cleanup_and_init_failure(self):
        library = fixture()
        library.nvmlDeviceGetCount_v2 = scalar(2)
        with self.assertRaises(ValueError):
            agent.read_nvml("none", library)
        library.nvmlShutdown.assert_called_once()
        library.nvmlInit_v2.return_value = 9
        with self.assertRaises(OSError):
            agent.read_nvml("none", library)
        library.nvmlShutdown.assert_called_once()

    def test_native_failure_timeout_or_invalid_output_preserves_system_without_fallback(
        self,
    ):
        config = {
            "host": "alpha",
            "token": "private-token",
            "interval": 30,
            "gpu": {"provider": "nvml", "timeout": 2, "processes": "none"},
        }
        for result in (
            subprocess.TimeoutExpired("probe", 2),
            subprocess.CompletedProcess([], -11, b"", b"secret"),
            subprocess.CompletedProcess([], 0, b"invalid", b""),
        ):
            with (
                patch.object(agent, "system_data", return_value={"cpu_percent": 0}),
                patch.object(agent, "gpu_data", side_effect=AssertionError),
                patch.object(agent.subprocess, "run", side_effect=[result]) as run,
            ):
                payload = agent.make_report(config)
            self.assertIn(str(REPORTER), run.call_args.args[0])
            self.assertNotIn("private-token", str(run.call_args))
            self.assertEqual(run.call_args.kwargs["timeout"], 2)
            self.assertEqual(payload["gpu_provider"], "nvml")
            self.assertEqual(payload["system"], {"cpu_percent": 0})
            self.assertIsNone(payload["error"])
            self.assertTrue(payload["warnings"])
            self.assertEqual(payload["gpus"], [])
            self.assertNotIn("secret", json.dumps(payload))
