"""Optional storage history, keyed to the existing (host, ts) sample identity.

Create the extension only when the first storage observation arrives. Legacy
databases stay readable in place, and require no rewrite or backfill.
"""

SERIES = """
    , AVG(disk_read_bytes_s) AS disk_read_bytes_s
    , AVG(disk_write_bytes_s) AS disk_write_bytes_s
"""
MEASURES = """
    , AVG(disk_read_bytes_s) AS avg_disk_read_bytes_s
    , AVG(disk_write_bytes_s) AS avg_disk_write_bytes_s
    , AVG(disk_read_iops) AS avg_disk_read_iops
    , AVG(disk_write_iops) AS avg_disk_write_iops
    , MAX(disk_busy_percent) AS peak_disk_busy_percent
    , MAX(disk_temperature_c) AS peak_disk_temperature_c
"""


def exists(db):
    return (
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='storage_samples'"
        ).fetchone()
        is not None
    )


def _observations(system):
    devices = system.get("block_devices", [])

    def total(field):
        key = "disk_" + field
        if key in system:
            return system[key]
        if (
            devices
            and system.get("block_device_count", len(devices)) == len(devices)
            and all(d.get(field) is not None for d in devices)
        ):
            return sum(d[field] for d in devices)
        return None

    return (
        system.get("disk_read_bytes_s"),
        system.get("disk_write_bytes_s"),
        total("read_iops"),
        total("write_iops"),
        max(
            (d["busy_percent"] for d in devices if d.get("busy_percent") is not None),
            default=None,
        ),
        max(
            (
                d["temperature_c"]
                for d in system.get("smart", [])
                if d.get("temperature_c") is not None
            ),
            default=None,
        ),
    )


class StorageWriter:
    """Shares its caller's transaction, including first-use DDL and rollback."""

    def __init__(self, db):
        self.db = db
        self.ready = exists(db)

    def record(self, key, system):
        values = _observations(system)
        if not any(value is not None for value in values):
            if self.ready:
                self.db.execute(
                    "DELETE FROM storage_samples WHERE host=? AND ts=?", key
                )
            return
        if not self.ready:
            self.db.execute("""
                CREATE TABLE storage_samples (
                    host TEXT NOT NULL, ts REAL NOT NULL,
                    disk_read_bytes_s REAL, disk_write_bytes_s REAL,
                    disk_read_iops REAL, disk_write_iops REAL,
                    disk_busy_percent REAL, disk_temperature_c REAL,
                    PRIMARY KEY (host, ts)
                ) WITHOUT ROWID
            """)
            self.db.execute("CREATE INDEX storage_samples_ts ON storage_samples(ts)")
            self.ready = True
        self.db.execute(
            "INSERT OR REPLACE INTO storage_samples VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (*key, *values),
        )
