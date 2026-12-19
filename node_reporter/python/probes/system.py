"""Linux system, network and filesystem sampling."""

import csv
import io
import os
import re
import time

from probes.block_io import block_counters, block_metrics
from probes.common import read_text


def cpu_ticks():
    # guest / guest_nice are already included in user / nice.
    values = [int(v) for v in read_text("/proc/stat").splitlines()[0].split()[1:9]]
    return sum(values), values[3] + values[4]


def counters():
    rx, tx = 0, 0
    for line in read_text("/proc/net/dev").splitlines()[2:]:
        name, values = line.split(":", 1)
        if name.strip().startswith(("lo", "veth", "docker", "br-", "virbr")):
            continue
        fields = values.split()
        rx += int(fields[0])
        tx += int(fields[8])
    return rx, tx


def memory():
    values = {}
    for line in read_text("/proc/meminfo").splitlines():
        key, value = line.split(":", 1)
        values[key] = int(value.split()[0]) * 1024
    total = values["MemTotal"]
    available = values.get(
        "MemAvailable", sum(values.get(k, 0) for k in ("MemFree", "Buffers", "Cached"))
    )
    used = max(0, total - available)
    swap_total = values.get("SwapTotal", 0)
    swap_used = max(0, swap_total - values.get("SwapFree", 0))
    return {
        "memory_total_bytes": total,
        "memory_used_bytes": used,
        "memory_percent": round(used / total * 100, 2),
        "swap_total_bytes": swap_total,
        "swap_used_bytes": swap_used,
        "swap_percent": round(swap_used / swap_total * 100, 2) if swap_total else 0,
    }


def disks():
    result, devices = [], set()
    mounts = []
    for row in csv.reader(io.StringIO(read_text("/proc/mounts")), delimiter=" "):
        if len(row) < 3:
            continue
        device, mount, kind = row[:3]
        if mount != "/" and kind not in (
            "ext2",
            "ext3",
            "ext4",
            "xfs",
            "btrfs",
            "zfs",
            "nfs",
            "nfs4",
            "lustre",
        ):
            continue
        mount = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), mount)
        mounts.append((device, mount, kind))
    for device, mount, kind in sorted(mounts, key=lambda item: len(item[1])):
        if device in devices:
            continue
        try:
            info = os.statvfs(mount)
            total = info.f_blocks * info.f_frsize
            used = (info.f_blocks - info.f_bfree) * info.f_frsize
            available = max(0, info.f_bavail * info.f_frsize)
            if total and len(mount) <= 1024:
                files = info.f_files if 0 < info.f_files <= 2**60 else None
                free = info.f_ffree if files and 0 <= info.f_ffree <= files else None
                result.append(
                    {
                        "mount": mount,
                        "fs_type": kind[:64],
                        "inodes_total": files,
                        "inodes_free": free,
                        "inode_percent": round((files - free) * 100 / files, 2)
                        if free is not None
                        else None,
                        "total_bytes": total,
                        "used_bytes": used,
                        "available_bytes": available,
                        "percent": round(used / (used + available) * 100, 2)
                        if used + available
                        else 0,
                    }
                )
                devices.add(device)
                if len(result) == 256:
                    break
        except OSError:
            continue
    return result


def system_data():
    first_cpu = cpu_ticks()
    first_io = counters()
    first_block = block_counters()
    started = time.monotonic()
    time.sleep(0.25)
    last_cpu = cpu_ticks()
    last_io = counters()
    last_block = block_counters()
    elapsed = time.monotonic() - started
    delta = last_cpu[0] - first_cpu[0]
    cpu = (1 - (last_cpu[1] - first_cpu[1]) / delta) * 100 if delta > 0 else None
    rates = [max(0, (b - a) / elapsed) for a, b in zip(first_io, last_io)]
    os_name = os.uname().sysname
    try:
        for line in read_text("/etc/os-release").splitlines():
            if line.startswith("PRETTY_NAME="):
                os_name = line.split("=", 1)[1].strip('"')
    except OSError:
        pass
    system = {
        **memory(),
        "hostname": os.uname().nodename,
        "os": os_name,
        "kernel": os.uname().release,
        "cpu_count": os.cpu_count(),
        "cpu_percent": round(max(0, min(100, cpu)), 2) if cpu is not None else None,
        "uptime_seconds": float(read_text("/proc/uptime").split()[0]),
        "load": list(os.getloadavg()),
        "disks": disks(),
        "network_rx_bytes_s": round(rates[0]),
        "network_tx_bytes_s": round(rates[1]),
        **block_metrics(first_block, last_block, elapsed),
    }
    return system
