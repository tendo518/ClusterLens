"""Whole-device I/O from Linux diskstats, sampled alongside CPU and network."""

import os
import re

from probes.common import read_text


def block_counters():
    try:
        devices = {
            name
            for name in os.listdir("/sys/block")
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_!.-]{0,63}", name)
            and not name.startswith(("loop", "ram", "zram", "dm-", "md", "sr"))
        }
        rows = read_text("/proc/diskstats").splitlines()
    except OSError:
        return None
    result = {}
    for row in rows:
        fields = row.split()
        if len(fields) < 14 or fields[2] not in devices:
            continue
        try:
            # Linux diskstats fields 1–11. Sector counters use 512-byte units
            # even on a device with a larger logical or physical block size.
            values = tuple(int(v) for v in fields[3:14])
        except ValueError:
            continue
        if min(values) >= 0:
            result[fields[2]] = values
    return result


def _device_io(name, previous, current, elapsed):
    def delta(index):
        if previous is not None and current[index] >= previous[index]:
            return current[index] - previous[index]
        return None

    def rate(index, multiplier=1):
        value = delta(index)
        if value is None or elapsed <= 0:
            return None
        value = value * multiplier / elapsed
        return round(value, 2) if value <= 10**16 else None

    def latency(ms, count):
        duration, completed = delta(ms), delta(count)
        if duration is None or not completed:
            return None
        return round(duration / completed, 2) if duration <= 2**32 * completed else None

    busy = rate(9)
    return {
        "name": name,
        "read_bytes_s": rate(2, 512),
        "write_bytes_s": rate(6, 512),
        "read_iops": rate(0),
        "write_iops": rate(4),
        "read_latency_ms": latency(3, 0),
        "write_latency_ms": latency(7, 4),
        "busy_percent": min(100.0, round(busy / 10, 2)) if busy is not None else None,
        "in_flight": current[8] if current[8] < 2**32 else None,
    }


def block_metrics(before, after, elapsed):
    """Keep totals for all devices, including those past the detail limit."""
    rows = [
        _device_io(name, (before or {}).get(name), current, elapsed)
        for name, current in sorted((after or {}).items())
    ]

    def total(key):
        if (
            not rows
            or before is None
            or before.keys() != after.keys()
            or any(r[key] is None for r in rows)
        ):
            return None
        value = round(sum(r[key] for r in rows), 2)
        return value if value <= 10**16 else None

    return {
        "block_devices": rows[:128],
        "block_device_count": len(rows) if after is not None else None,
        "disk_read_iops": total("read_iops"),
        "disk_write_iops": total("write_iops"),
        "disk_read_bytes_s": total("read_bytes_s"),
        "disk_write_bytes_s": total("write_bytes_s"),
    }
