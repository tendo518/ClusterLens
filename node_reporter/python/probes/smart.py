"""Opt-in smartctl JSON health checks. No SMART settings or tests are changed."""

import json
import re
import shutil
import subprocess
import time

from probes.linux_health import linux_health

SMART_DEVICE = r"/dev/((sd|hd|vd|xvd)[a-z]{1,3}|nvme[0-9]{1,4}(n[0-9]{1,6})?)"
STORAGE_CONFIG_ERROR = "存储采集配置无效"
ATA_ATTRIBUTES = {
    5: "reallocated_sectors",
    197: "pending_sectors",
    198: "uncorrectable_sectors",
    199: "crc_errors",
}


def validate_storage_config(value):
    if not isinstance(value, dict) or set(value) - {
        "smart",
        "devices",
        "timeout",
        "source",
    }:
        raise ValueError(STORAGE_CONFIG_ERROR)
    source = value.get("source", "smartctl")
    enabled, devices, timeout = (
        value.get("smart", False),
        value.get("devices", []),
        value.get("timeout", 5),
    )
    if (
        type(enabled) is not bool
        or source not in ("smartctl", "system")
        or type(timeout) is not int
        or not 1 <= timeout <= 20
        or not isinstance(devices, list)
        or len(devices) > 32
        or (devices and not enabled)
        or any(
            not isinstance(d, str) or not re.fullmatch(SMART_DEVICE, d) for d in devices
        )
        or len(devices) != len(set(devices))
    ):
        raise ValueError(STORAGE_CONFIG_ERROR)
    return {
        "smart": enabled,
        "devices": list(devices),
        "timeout": timeout,
        "source": source,
    }


def _smart_int(value, maximum=2**53 - 1, minimum=0):
    return value if type(value) is int and minimum <= value <= maximum else None


def _smart_text(value):
    if isinstance(value, str) and value.isprintable():
        return value[:128]
    return None


def _section(data, key):
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def parse_smart(device, payload, status):
    """Decode known fields only. High exit bits can accompany valuable failure data."""
    if not isinstance(payload, dict) or not 0 <= status <= 255 or status & 3:
        raise ValueError("SMART unavailable")
    nvme = _section(payload, "nvme_smart_health_information_log")
    passed = _section(payload, "smart_status").get("passed")
    temperature = _section(payload, "temperature").get(
        "current", nvme.get("temperature")
    )
    power = _section(payload, "power_on_time").get("hours", nvme.get("power_on_hours"))
    result = {
        "device": device,
        "read_status": "partial" if status & 4 else "ok",
        "protocol": _smart_text(_section(payload, "device").get("protocol")),
        "model": _smart_text(
            payload.get("model_name") or payload.get("scsi_model_name")
        ),
        "passed": False if status & 8 else passed if type(passed) is bool else None,
        "temperature_c": _smart_int(temperature, 200, -80),
        "power_on_hours": _smart_int(power),
        "power_cycles": _smart_int(
            payload.get("power_cycle_count", nvme.get("power_cycles"))
        ),
        "percentage_used": _smart_int(
            nvme.get(
                "percentage_used",
                _section(payload, "endurance_used").get("current_percent"),
            ),
            255,
        ),
        "available_spare_percent": _smart_int(nvme.get("available_spare"), 100),
        "spare_threshold_percent": _smart_int(
            nvme.get("available_spare_threshold"), 100
        ),
        "critical_warning": _smart_int(nvme.get("critical_warning"), 255),
        "media_errors": _smart_int(nvme.get("media_errors")),
        "unsafe_shutdowns": _smart_int(nvme.get("unsafe_shutdowns")),
        "error_log_entries": _smart_int(nvme.get("num_err_log_entries")),
        "prefail_now": bool(status & 16),
    }
    attributes = _section(payload, "ata_smart_attributes").get("table")
    if isinstance(attributes, list):
        for row in attributes:
            if isinstance(row, dict):
                field = ATA_ATTRIBUTES.get(_smart_int(row.get("id"), 255))
                if field:
                    result[field] = _smart_int(_section(row, "raw").get("value"))
    if not any(
        result.get(k) is not None
        for k in (
            "passed",
            "temperature_c",
            "percentage_used",
            "critical_warning",
            "media_errors",
            *ATA_ATTRIBUTES.values(),
        )
    ):
        return {"device": device, "read_status": "unavailable"}
    return result


def _read_smart(binary, device, timeout):
    # Distinct standby exit code to avoid treating device-open failures as sleep.
    # NVMe has no ATA standby check. No command runs through a shell or sudo.
    command = [binary, "--json", "--info", "--health", "--attributes"]
    if not device.startswith("/dev/nvme"):
        command.extend(["--nocheck", "standby,3"])
    result = subprocess.run(
        command + [device],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        timeout=timeout,
        check=False,
    )
    if result.returncode == 3 and not device.startswith("/dev/nvme"):
        return {"device": device, "read_status": "standby"}
    if len(result.stdout) > 512 * 1024:
        raise ValueError("SMART response too large")
    return parse_smart(device, json.loads(result.stdout), result.returncode)


def smart_data(config, block_devices):
    settings = validate_storage_config(config)
    if not settings["smart"]:
        return [], []
    devices = settings["devices"] or [
        "/dev/" + row["name"]
        for row in block_devices
        if re.fullmatch(SMART_DEVICE, "/dev/" + row["name"])
    ]
    if not devices:
        return [], ["SMART 未发现支持的本地设备"]
    system_source = settings["source"] == "system"
    binary = None if system_source else shutil.which("smartctl")
    warnings = []
    if not system_source and not binary:
        warnings.append("SMART 不可用，请检查 smartctl 是否已安装")
    if len(devices) > 32:
        warnings.append("SMART 仅检查前 32 个设备，请按需指定 devices")
    deadline = time.monotonic() + settings["timeout"]
    result = []
    for device in devices[:32]:
        remaining = deadline - time.monotonic()
        if (system_source or binary) and remaining > 0:
            try:
                result.append(
                    linux_health(device, remaining)
                    if system_source
                    else _read_smart(binary, device, remaining)
                )
                continue
            except (
                OSError,
                ValueError,
                OverflowError,
                RecursionError,
                subprocess.SubprocessError,
            ):
                pass
        result.append({"device": device, "read_status": "unavailable"})
    return result, warnings
