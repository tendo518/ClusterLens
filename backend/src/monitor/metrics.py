"""Compact views for monitoring clients that do not need process identities."""

from collections import Counter
from copy import deepcopy

from .health import measurement_alerts


def summary(snapshot):
    system, gpus = snapshot["system"], snapshot["gpus"]
    utilization = [
        gpu["utilization"] for gpu in gpus if gpu.get("utilization") is not None
    ]
    online = snapshot["status"] in ("online", "warning")
    missing_gpu_source = not gpus and snapshot.get("gpu_provider") in ("dcgm", "nvml")

    def maximum(rows, field):
        return max(
            (row[field] for row in rows if row.get(field) is not None), default=None
        )

    return {
        "name": snapshot["name"],
        "status": snapshot["status"],
        "last_seen": snapshot.get("last_seen"),
        "received_at": snapshot.get("received_at"),
        "warning_count": len(snapshot.get("warnings", ())),
        "cpu_percent": system.get("cpu_percent"),
        "memory_percent": system.get("memory_percent"),
        "max_disk_percent": maximum(system.get("disks", ()), "percent"),
        "disk_read_bytes_s": system.get("disk_read_bytes_s"),
        "disk_write_bytes_s": system.get("disk_write_bytes_s"),
        "max_disk_busy_percent": maximum(
            system.get("block_devices", ()), "busy_percent"
        ),
        "max_disk_temperature_c": maximum(system.get("smart", ()), "temperature_c"),
        "gpu_provider": snapshot.get("gpu_provider"),
        "gpu_count": len(gpus) if online and not missing_gpu_source else None,
        "max_gpu_temperature_c": maximum(gpus, "temperature"),
        "gpu_utilization_percent": sum(utilization) / len(utilization)
        if utilization
        else None,
        "gpu_measured_count": len(utilization),
    }


def cluster_metrics(snapshots, status, offset, limit):
    counts = Counter(s["status"] for s in snapshots)
    matches = [s for s in snapshots if status is None or s["status"] == status]
    page = matches[offset : offset + limit]
    return {
        "counts": {
            key: counts[key] for key in ("online", "warning", "offline", "pending")
        },
        "total": len(matches),
        "next_offset": offset + limit if offset + limit < len(matches) else None,
        "hosts": [summary(s) for s in page],
    }


def node_metrics(snapshot):
    # No address, process path, username, PID, arbitrary probe message or error
    # text. Only use the validated measurement trees and explicit coverage.
    gpus = []
    for gpu in snapshot["gpus"]:
        metrics = {k: v for k, v in gpu.items() if k != "processes"}
        metrics["process_count"] = (
            len(gpu["processes"]) if gpu.get("processes_available", True) else None
        )
        gpus.append(metrics)
    return {
        **summary(snapshot),
        "collected_at": snapshot.get("collected_at"),
        "collection_ms": snapshot.get("collection_ms"),
        "alerts": measurement_alerts(snapshot["system"], snapshot["gpus"]),
        "system": deepcopy(
            {k: v for k, v in snapshot["system"].items() if k != "hostname"}
        ),
        "gpus": deepcopy(gpus),
    }
