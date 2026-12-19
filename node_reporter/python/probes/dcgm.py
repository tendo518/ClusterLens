"""Decode exporter samples and join optional process records by GPU UUID."""

import re
import subprocess
import time
from decimal import Decimal, InvalidOperation
from http.client import HTTPException

from probes.dcgm_http import DCGM_MAX_BYTES, read_dcgm_metrics
from probes.gpu_config import GPU_CONFIG_ERROR, validate_gpu_config
from probes.nvidia_smi import gpu_data

# metric -> (output field, maximum, integer, multiplier). FB_FREE/RESERVED are
# internal inputs, never guesses: deriving a total requires all three parts.
_DCGM_BASIC = {
    "DCGM_FI_DEV_GPU_UTIL": ("utilization", 100, False, 1),
    "DCGM_FI_DEV_FB_USED": ("memory_used_mb", 10**9, False, 1),
    "DCGM_FI_DEV_FB_TOTAL": ("memory_total_mb", 10**9, False, 1),
    "DCGM_FI_DEV_FB_FREE": ("free_mb", 10**9, False, 1),
    "DCGM_FI_DEV_FB_RESERVED": ("reserved_mb", 10**9, False, 1),
    "DCGM_FI_DEV_GPU_TEMP": ("temperature", 200, False, 1),
    "DCGM_FI_DEV_POWER_USAGE": ("power_w", 100000, False, 1),
    "DCGM_FI_DEV_POWER_MGMT_LIMIT": ("power_limit_w", 100000, False, 1),
    "DCGM_FI_DEV_FAN_SPEED": ("fan_percent", 100, False, 1),
}
_DCGM_OPTIONAL = {
    "DCGM_FI_PROF_SM_ACTIVE": ("sm_active_percent", 1, False, 100),
    "DCGM_FI_PROF_SM_OCCUPANCY": ("sm_occupancy_percent", 1, False, 100),
    "DCGM_FI_PROF_PIPE_TENSOR_ACTIVE": ("tensor_active_percent", 1, False, 100),
    "DCGM_FI_PROF_DRAM_ACTIVE": ("dram_active_percent", 1, False, 100),
    "DCGM_FI_PROF_PCIE_RX_BYTES": ("pcie_rx_bytes_s", 10**16, False, 1),
    "DCGM_FI_PROF_PCIE_TX_BYTES": ("pcie_tx_bytes_s", 10**16, False, 1),
    "DCGM_FI_PROF_NVLINK_RX_BYTES": ("nvlink_rx_bytes_s", 10**16, False, 1),
    "DCGM_FI_PROF_NVLINK_TX_BYTES": ("nvlink_tx_bytes_s", 10**16, False, 1),
    "DCGM_FI_DEV_MEMORY_TEMP": ("memory_temperature", 200, False, 1),
    "DCGM_FI_DEV_SM_CLOCK": ("sm_clock_mhz", 10**6, False, 1),
    "DCGM_FI_DEV_MEM_CLOCK": ("memory_clock_mhz", 10**6, False, 1),
    "DCGM_FI_DEV_ECC_SBE_VOL_TOTAL": ("ecc_sbe_volatile", 2**53 - 1, True, 1),
    "DCGM_FI_DEV_ECC_DBE_VOL_TOTAL": ("ecc_dbe_volatile", 2**53 - 1, True, 1),
    "DCGM_FI_DEV_XID_ERRORS": ("xid_last", 2**31 - 1, True, 1),
}
_DCGM_METRICS = dict(_DCGM_BASIC, **_DCGM_OPTIONAL)
_DCGM_ROW = re.compile(
    r"([A-Za-z_:][A-Za-z0-9_:]*)(?:\{(.*)\})?[ \t]+"
    r"([+-]?(?:(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|Inf)|NaN)"
    r"(?:[ \t]+([+-]?[0-9]+))?[ \t]*"
)
_DCGM_LABEL = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_DCGM_INVALID = "DCGM metrics invalid"


def _dcgm_labels(text):
    labels, position = {}, 0
    while position < len(text):
        while position < len(text) and text[position] in " \t":
            position += 1
        match = _DCGM_LABEL.match(text, position)
        if not match or len(labels) >= 64:
            raise ValueError(_DCGM_INVALID)
        key = match.group()
        position = match.end()
        while position < len(text) and text[position] in " \t":
            position += 1
        if text[position : position + 1] != "=":
            raise ValueError(_DCGM_INVALID)
        position += 1
        while position < len(text) and text[position] in " \t":
            position += 1
        if text[position : position + 1] != '"' or key in labels:
            raise ValueError(_DCGM_INVALID)
        position += 1
        value = []
        while position < len(text) and text[position] != '"':
            char = text[position]
            position += 1
            if char == "\\":
                if position == len(text) or text[position] not in ("\\", '"', "n"):
                    raise ValueError(_DCGM_INVALID)
                char = {"\\": "\\", '"': '"', "n": "\n"}[text[position]]
                position += 1
            elif ord(char) < 32 or ord(char) == 127:
                raise ValueError(_DCGM_INVALID)
            value.append(char)
        if position == len(text):
            raise ValueError(_DCGM_INVALID)
        labels[key] = "".join(value)
        position += 1
        while position < len(text) and text[position] in " \t":
            position += 1
        if position == len(text):
            break
        if text[position] != ",":
            raise ValueError(_DCGM_INVALID)
        position += 1
        # A trailing comma is part of the Prometheus text label grammar.
        if not text[position:].strip(" \t"):
            break
    return labels


def _dcgm_number(value, spec):
    _, maximum, integer, multiplier = spec
    if (
        not value.is_finite()
        or value < 0
        or value > maximum
        or 2147483632 <= value <= 2147483647
        or 9223372036854775792 <= value <= 9223372036854775807
        or 140737488355328 <= value <= 140737488355343
        or (integer and value != value.to_integral_value())
    ):
        return None
    if integer:
        return int(value)
    converted = float(value) * multiplier
    # Do not turn numeric underflow into a measured idle/zero value.
    return None if converted == 0 and value != 0 else converted


def _warn_once(warnings, message):
    if message not in warnings:
        warnings.append(message)


def parse_dcgm_metrics(text, interval=30, now=None):
    """Parse only known physical-GPU metrics; never reuse a prior scrape.

    Optional Prometheus timestamps are milliseconds. Without a timestamp a
    sample establishes scrape observation time ONLY, not freshness of DCGM's
    underlying measurement (an exporter can keep exposing an old value).
    """
    if (
        not isinstance(text, str)
        or len(text) > DCGM_MAX_BYTES
        or len(text.encode("utf-8")) > DCGM_MAX_BYTES
    ):
        raise ValueError(_DCGM_INVALID)
    now = time.time() if now is None else now
    by_uuid, by_index, samples, warnings = {}, {}, {}, []
    rows = 0
    for line in text.split("\n"):
        line = line.strip(" \t\r")
        name = re.match(r"[A-Za-z_:][A-Za-z0-9_:]*", line)
        if not name or name.group() not in _DCGM_METRICS:
            continue
        rows += 1
        match = _DCGM_ROW.fullmatch(line) if len(line) <= 16384 else None
        if not match or rows > 32768 or len(match.group(3)) > 128:
            raise ValueError(_DCGM_INVALID)
        metric, raw_labels, raw_value, raw_timestamp = match.groups()
        labels = _dcgm_labels(raw_labels or "")
        try:
            value = Decimal(raw_value)
        except InvalidOperation:
            raise ValueError(_DCGM_INVALID) from None
        if raw_timestamp is not None and len(raw_timestamp) > 20:
            raise ValueError(_DCGM_INVALID)
        timestamp = int(raw_timestamp) if raw_timestamp is not None else None
        identifier = labels.get("UUID", "")
        if (
            "GPU_I_ID" in labels
            or "GPU_I_PROFILE" in labels
            or identifier.startswith("MIG-")
        ):
            _warn_once(warnings, "DCGM: MIG entities skipped")
            continue
        raw_index, model = labels.get("gpu", ""), labels.get("modelName", "")
        if (
            not re.fullmatch(r"[0-9]{1,4}", raw_index)
            or int(raw_index) > 1023
            or not re.fullmatch(r"GPU-[A-Za-z0-9-]+", identifier)
            or len(identifier) > 128
            or not model
            or len(model) > 255
        ):
            raise ValueError(_DCGM_INVALID)
        index = int(raw_index)
        drivers = [
            labels[k] for k in ("DCGM_FI_DRIVER_VERSION", "driver") if labels.get(k)
        ]
        if any(len(driver) > 128 for driver in drivers) or len(set(drivers)) > 1:
            raise ValueError(_DCGM_INVALID)
        driver = drivers[0] if drivers else None
        if index in by_index and by_index[index] != identifier:
            raise ValueError(_DCGM_INVALID)
        if identifier not in by_uuid:
            if len(by_uuid) >= 128:
                raise ValueError(_DCGM_INVALID)
            by_uuid[identifier] = {
                "index": index,
                "uuid": identifier,
                "name": model,
                "driver": driver,
            }
            by_index[index] = identifier
        gpu = by_uuid[identifier]
        if (
            gpu["index"] != index
            or gpu["name"] != model
            or (gpu["driver"] and driver and gpu["driver"] != driver)
        ):
            raise ValueError(_DCGM_INVALID)
        if driver:
            gpu["driver"] = driver
        key = (identifier, metric)
        sample = ("NaN" if value.is_nan() else value, timestamp)
        if key in samples and samples[key] != sample:
            raise ValueError(_DCGM_INVALID)
        samples[key] = sample
        converted = _dcgm_number(value, _DCGM_METRICS[metric])
        if converted is None:
            _warn_once(
                warnings, "DCGM: invalid or unsupported metric values are unknown"
            )
        if timestamp is not None and (
            now - timestamp / 1000 > max(60, 2 * interval)
            or timestamp / 1000 - now > 60
        ):
            converted = None
            _warn_once(warnings, "DCGM: stale or future metric timestamps are unknown")
        gpu[_DCGM_METRICS[metric][0]] = converted
    result = []
    for gpu in sorted(by_uuid.values(), key=lambda item: item["index"]):
        used, total = gpu.get("memory_used_mb"), gpu.get("memory_total_mb")
        parts = [used, gpu.get("free_mb"), gpu.get("reserved_mb")]
        if total is None and all(part is not None for part in parts):
            total = sum(parts)
            if total > 10**9:
                total = None
                _warn_once(
                    warnings, "DCGM: invalid or unsupported metric values are unknown"
                )
        gpu["memory_total_mb"] = total
        gpu["memory_percent"] = (
            round(used / total * 100, 2)
            if used is not None and total and used <= total
            else None
        )
        for field, _, _, _ in _DCGM_BASIC.values():
            gpu.setdefault(field, None)
        gpu.pop("free_mb")
        gpu.pop("reserved_mb")
        gpu["dcgm"] = {
            spec[0]: gpu.pop(spec[0], None) for spec in _DCGM_OPTIONAL.values()
        }
        gpu["processes"], gpu["processes_available"] = [], False
        result.append(gpu)
    if not result:
        _warn_once(warnings, "DCGM: no physical GPU metrics")
    return result, warnings


def _dcgm_processes(gpus, warnings):
    """Supplement by UUID only; no nvidia-smi base metric is ever copied."""
    try:
        supplementary, errors = gpu_data()
        if errors or len(supplementary) > 128:
            raise ValueError("processes unavailable")
        matches, total = {}, 0
        identifiers = {gpu["uuid"] for gpu in gpus}
        for source in supplementary:
            identifier = source.get("uuid")
            if identifier not in identifiers:
                continue
            if identifier in matches:
                raise ValueError("process UUID ambiguous")
            rows = source["processes"]
            if not isinstance(rows, list):
                raise TypeError("processes invalid")
            total += len(rows)
            if total > 4096:
                raise ValueError("process limit exceeded")
            for row in rows:
                if (
                    not isinstance(row, dict)
                    or type(row.get("pid")) is not int
                    or not 1 <= row["pid"] <= 2**31
                    or not isinstance(row.get("name"), str)
                    or len(row["name"]) > 2048
                    or (
                        row.get("user") is not None
                        and (not isinstance(row["user"], str) or len(row["user"]) > 255)
                    )
                    or not isinstance(row.get("type", "C"), str)
                    or len(row.get("type", "C")) > 32
                ):
                    raise ValueError("processes invalid")
                memory_mb = row.get("memory_mb")
                if memory_mb is not None and (
                    type(memory_mb) not in (int, float) or not 0 <= memory_mb <= 10**9
                ):
                    raise ValueError("processes invalid")
            matches[identifier] = rows
        # Only attach once all supplementary rows passed bounds/identity checks.
        for gpu in gpus:
            if gpu["uuid"] in matches:
                gpu["processes"] = matches[gpu["uuid"]]
                gpu["processes_available"] = True
        if any(not gpu["processes_available"] for gpu in gpus):
            _warn_once(warnings, "DCGM: process information is unknown (no UUID match)")
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OverflowError,
        subprocess.SubprocessError,
    ):
        _warn_once(
            warnings, "DCGM: process information is unknown (nvidia-smi unavailable)"
        )


def dcgm_gpu_data(config, interval=30):
    config = validate_gpu_config(config)
    if config["provider"] != "dcgm":
        raise ValueError(GPU_CONFIG_ERROR)
    try:
        gpus, warnings = parse_dcgm_metrics(
            read_dcgm_metrics(config), interval=interval
        )
    except (OSError, ValueError, HTTPException):
        return [], ["DCGM GPU metrics unavailable"]
    # Deliberately disabled process collection is represented by the explicit
    # availability flag/UI, not a permanent node-health warning.
    if config["processes"] == "nvidia-smi" and gpus:
        _dcgm_processes(gpus, warnings)
    return gpus, warnings
