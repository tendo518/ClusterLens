"""Read NVIDIA-SMI XML, including the process table."""
# ruff: noqa: UP021, UP022 -- subprocess text/capture_output require Python 3.7.

import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from probes.common import process_user


def number(text):
    if not text:
        return None
    match = re.match(r"^\s*(-?\d+(?:\.\d+)?)", str(text))
    return float(match.group(1)) if match else None


def gpu_data():
    if not shutil.which("nvidia-smi"):
        return [], []
    try:
        # capture_output / text were added in Python 3.7; some nodes still run 3.6.
        result = subprocess.run(
            ["nvidia-smi", "-q", "-x"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=False,
        )
        if result.returncode:
            return [], ["nvidia-smi 采集失败：" + result.stderr.strip()[:240]]
        root = ET.fromstring(result.stdout)
    except (OSError, subprocess.TimeoutExpired, ET.ParseError) as exc:
        return [], ["GPU 信息读取失败：" + str(exc)[:240]]
    gpus = []
    for index, gpu in enumerate(root.findall("gpu")):

        def value(path, gpu=gpu):
            return number(gpu.findtext(path))

        memory_used = value("fb_memory_usage/used")
        memory_total = value("fb_memory_usage/total")
        power = value("gpu_power_readings/power_draw")
        if power is None:
            power = value("power_readings/power_draw")
        limit = value("gpu_power_readings/power_limit")
        if limit is None:
            limit = value("power_readings/power_limit")
        processes = []
        for process in gpu.findall("processes/process_info"):
            raw_pid = number(process.findtext("pid"))
            if not raw_pid or raw_pid < 0:
                continue
            pid = int(raw_pid)
            processes.append(
                {
                    "pid": pid,
                    "user": process_user(pid),
                    "name": process.findtext("process_name") or "未知进程",
                    "type": process.findtext("type", "C"),
                    "memory_mb": number(process.findtext("used_memory")),
                }
            )
        gpus.append(
            {
                "index": int(
                    value("minor_number")
                    if value("minor_number") is not None
                    else index
                ),
                "uuid": gpu.findtext("uuid"),
                "name": gpu.findtext("product_name", "NVIDIA GPU"),
                "driver": root.findtext("driver_version"),
                "utilization": value("utilization/gpu_util"),
                "memory_used_mb": memory_used,
                "memory_total_mb": memory_total,
                "memory_percent": round(memory_used / memory_total * 100, 2)
                if memory_used is not None and memory_total
                else None,
                "temperature": value("temperature/gpu_temp"),
                "power_w": power,
                "power_limit_w": limit,
                "fan_percent": value("fan_speed"),
                "processes": processes,
            }
        )
    return gpus, []
