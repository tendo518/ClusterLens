"""Normalize physical GPU measurements and isolate native driver faults."""

import json
import os
import subprocess
import sys

from probes.common import process_user
from probes.gpu_config import GPU_CONFIG_ERROR, validate_gpu_config
from probes.nvml_api import NvmlApi


def _mib(value):
    # NVML_VALUE_NOT_AVAILABLE is an unsigned all-ones sentinel.
    return round(value / 1048576.0, 3) if 0 <= value <= 10**9 * 1048576 else None


def _nvml_processes(api, device, remaining):
    processes = {}
    for kind in ("Compute", "Graphics"):
        entries = api.processes(device, kind)
        if entries is None:
            return None
        for pid, used in entries:
            if not 1 <= pid <= 2**31:
                return None
            if pid not in processes:
                if len(processes) >= remaining:
                    return None
                processes[pid] = {
                    "pid": pid,
                    "name": api.text("SystemGetProcessName", api.c.c_uint(pid))
                    or "未知进程",
                    "user": process_user(pid),
                    "memory_mb": _mib(used),
                    "type": kind[0],
                }
            else:
                # Compute + graphics can reference the same allocation. Never add it twice.
                row = processes[pid]
                if kind[0] not in row["type"]:
                    row["type"] = "C+G"
                if row["memory_mb"] != _mib(used):
                    row["memory_mb"] = None
    return list(processes.values())


def _nvml_device(api, device, index, driver):
    def scalar(name, maximum, *args, **options):
        return api.scalar(device, name, maximum, *args, **options)

    memory, util = api.memory(device), api.utilization(device)
    total = _mib(memory.total) if memory and memory.total else None
    used = _mib(memory.used) if memory and memory.used <= memory.total else None
    power = scalar("PowerUsage", 10**8)
    limit = scalar("PowerManagementLimit", 10**8)
    minor = scalar("MinorNumber", 1023)
    identifier = api.text("DeviceGetUUID", device)
    return {
        "index": index if minor is None else minor,
        "uuid": identifier if identifier and len(identifier) <= 128 else None,
        "name": api.text("DeviceGetName", device) or "NVIDIA GPU",
        "driver": driver,
        "memory_used_mb": used,
        "memory_total_mb": total,
        "memory_percent": round(used / total * 100, 2)
        if total and used is not None
        else None,
        "temperature": scalar("Temperature", 200, 0),
        "fan_percent": scalar("FanSpeed", 100),
        "power_w": power / 1000.0 if power is not None else None,
        "power_limit_w": limit / 1000.0 if limit is not None else None,
        "utilization": util.gpu if util and util.gpu <= 100 else None,
        "nvml": {
            "memory_utilization_percent": util.memory
            if util and util.memory <= 100
            else None,
            "sm_clock_mhz": scalar("ClockInfo", 10**6, 1),
            "memory_clock_mhz": scalar("ClockInfo", 10**6, 2),
            "performance_state": scalar("PerformanceState", 15),
            "pcie_tx_kb_s": scalar("PcieThroughput", 2**32 - 2, 0),
            "pcie_rx_kb_s": scalar("PcieThroughput", 2**32 - 2, 1),
            "pcie_link_gen": scalar("CurrPcieLinkGeneration", 16),
            "pcie_link_width": scalar("CurrPcieLinkWidth", 128),
            "ecc_sbe_volatile": scalar("TotalEccErrors", 2**53 - 1, 0, 0, wide=True),
            "ecc_dbe_volatile": scalar("TotalEccErrors", 2**53 - 1, 1, 0, wide=True),
        },
        "processes": [],
        "processes_available": False,
    }


def read_nvml(processes, library=None):
    """Child only. An unreadable GPU or API does not discard other devices."""
    gpus, warnings, indices, uuids = [], [], set(), set()
    remaining = 4096
    with NvmlApi(library) as api:
        driver = api.text("SystemGetDriverVersion")
        for index in range(api.count()):
            device = api.handle(index)
            if device is None:
                if "NVML 部分 GPU 无法读取" not in warnings:
                    warnings.append("NVML 部分 GPU 无法读取")
                continue
            gpu = _nvml_device(api, device, index, driver[:128] if driver else None)
            if gpu["index"] in indices or (gpu["uuid"] and gpu["uuid"] in uuids):
                raise ValueError("NVML GPU identity conflict")
            indices.add(gpu["index"])
            uuids.add(gpu["uuid"])
            if processes == "nvml":
                rows = _nvml_processes(api, device, remaining)
                if rows is not None:
                    remaining -= len(rows)
                    gpu.update(processes=rows, processes_available=True)
            gpus.append(gpu)
    if not gpus:
        warnings.append("NVML 未检测到可读取的 GPU")
    if processes == "nvml" and any(not g["processes_available"] for g in gpus):
        warnings.append("NVML 部分 GPU 进程信息不可读取")
    return sorted(gpus, key=lambda g: g["index"]), warnings


def nvml_gpu_data(config, script):
    config = validate_gpu_config(config)
    if config["provider"] != "nvml":
        raise ValueError(GPU_CONFIG_ERROR)
    # No config path, report body or credential is passed to the native probe.
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-I" if sys.flags.isolated else "-E",
                "-B",
                "-S",
                os.path.abspath(script),
                "--nvml-probe",
                config["processes"],
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=config["timeout"],
            check=False,
        )
        if result.returncode != 0 or len(result.stdout) > 8 * 1024 * 1024:
            raise ValueError("NVML child failed")
        gpus, warnings = json.loads(result.stdout)
        if not isinstance(gpus, list) or not isinstance(warnings, list):
            raise TypeError("NVML response invalid")
        return gpus, warnings
    except subprocess.TimeoutExpired:
        return [], ["NVML 采集超时"]
    except (OSError, ValueError, TypeError, RecursionError, subprocess.SubprocessError):
        return [], ["NVML 不可用，请检查 NVIDIA 驱动、动态库和设备权限"]
