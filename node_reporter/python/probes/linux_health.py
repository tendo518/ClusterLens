"""Read Linux NVMe sensors and recent ATA smartd logs as an ordinary user."""

import os
import re
import stat
import subprocess
import time
from pathlib import Path

SMART_LOG_DIR = Path("/var/lib/smartmontools")
SYS_BLOCK = Path("/sys/block")
SMART_LOG_MAX_AGE = 75 * 60


def _ata_serial(device, timeout):
    # Only use this identifier locally to match the disk to its attribute log.
    result = subprocess.run(
        ["udevadm", "info", "--query=property", "--name=" + device],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        check=True,
    )
    for line in result.stdout.decode("ascii", "replace").splitlines():
        key, _, value = line.partition("=")
        if key == "ID_SERIAL_SHORT" and re.fullmatch(r"[A-Za-z0-9_.+-]{4,128}", value):
            return value
    raise ValueError("No usable disk ID")


def _ata_record(serial):
    # Reject ambiguous matches, stale drives, symlinks and untrusted log files.
    matches = [
        p
        for p in SMART_LOG_DIR.iterdir()
        if p.name.startswith("attrlog.") and p.name.endswith("-" + serial + ".ata.csv")
    ]
    if len(matches) != 1 or SMART_LOG_DIR.is_symlink():
        raise ValueError("No unique smartd log")
    fd = os.open(str(matches[0]), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError("Invalid smartd log")
        stream.seek(max(0, info.st_size - 32768))
        lines = stream.read(32768).split(b"\n")
        if len(lines) < 2:
            raise ValueError("No complete smartd record")
        return lines[-2].decode("ascii").strip()


def parse_smartd_record(device, record, now):
    """Parse one timestamp followed by (attribute ID, normalized, raw) triples."""
    fields = record.strip().rstrip(";").split(";")
    stamp = time.mktime(time.strptime(fields[0], "%Y-%m-%d %H:%M:%S"))
    if not -60 <= now - stamp <= SMART_LOG_MAX_AGE or (len(fields) - 1) % 3:
        raise ValueError("Stale or malformed smartd record")
    raw = {}
    for k in range(1, len(fields), 3):
        attr, normalized, value = (int(n) for n in fields[k : k + 3])
        if (
            not 1 <= attr <= 255
            or attr in raw
            or not 0 <= normalized <= 255
            or not 0 <= value < 2**48
        ):
            raise ValueError("Invalid smartd attribute")
        raw[attr] = value
    result = {}
    for key, attr in (
        ("reallocated_sectors", 5),
        ("power_on_hours", 9),
        ("power_cycles", 12),
        ("pending_sectors", 197),
        ("uncorrectable_sectors", 198),
        ("crc_errors", 199),
    ):
        if attr in raw and raw[attr] < 2**32:
            result[key] = raw[attr]
    # Common ATA temperature attributes pack lifetime min/max into higher bytes.
    temperature = raw.get(194, raw.get(190))
    if temperature is not None and 0 < (temperature & 0xFF) <= 150:
        result["temperature_c"] = temperature & 0xFF
    if not result:
        raise ValueError("No supported smartd attributes")
    return dict(
        result,
        device=device,
        read_status="ok",
        source="smartd",
        protocol="ATA",
        observed_at=stamp,
    )


def linux_health(device, timeout):
    if device.startswith("/dev/nvme"):
        controller = re.match(r"/dev/(nvme[0-9]+)", device).group(1)
        if device == "/dev/" + controller:
            path = Path("/sys/class/nvme") / controller
        else:
            path = SYS_BLOCK / device[5:] / "device"
        sensors = [
            entry
            for entry in path.glob("hwmon[0-9]*")
            if (entry / "name").read_text().strip() == "nvme"
        ]
        if len(sensors) != 1:
            raise ValueError("No unique NVMe sensor")
        value = int((sensors[0] / "temp1_input").read_text())
        if not -80000 <= value <= 200000:
            raise ValueError("Invalid NVMe temperature")
        return {
            "device": device,
            "protocol": "NVMe",
            "source": "hwmon",
            "read_status": "ok",
            "temperature_c": round(value / 1000),
        }
    serial = _ata_serial(device, timeout)
    return parse_smartd_record(device, _ata_record(serial), time.time())
