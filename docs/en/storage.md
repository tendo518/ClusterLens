# Storage monitoring

Storage monitoring covers filesystem capacity, block-device I/O, and optional SMART health. The three sources are collected independently, so one unavailable source does not discard the others.

## Filesystems

The Reporter reads mounted filesystems with `statvfs` and reports total, used, available, utilization, total inode count, and inode utilization. A network filesystem can provide capacity without exposing the physical disk behind it.

Utilization is `used / (used + available)`. Values at 90% or above produce an attention warning.

## Block-device I/O

The Reporter reads `/proc/diskstats` and `/sys/block`, keeps whole devices, and excludes partitions, loop, ram, zram, device-mapper, and optical devices. Metrics include:

- `read_bytes_s` and `write_bytes_s`
- `read_iops` and `write_iops`
- `read_latency_ms` and `write_latency_ms`
- `busy_percent`
- `in_flight`

Rates come from counter differences between adjacent samples. Device changes, counter resets, and missing previous samples remain unknown. Details are limited to 128 devices.

## Direct `smartctl`

```json
{
  "storage": {
    "smart": true,
    "source": "smartctl",
    "devices": ["/dev/sda", "/dev/nvme0n1"],
    "timeout": 5
  }
}
```

ClusterLens performs read-only SMART queries. It does not install `smartctl`, invoke sudo, change SMART settings, or start self-tests. Available fields include model, protocol, temperature, power-on time, power-cycle count, reallocated sectors, pending sectors, uncorrectable sectors, NVMe percentage used, spare space, media errors, and critical warning bits.

## System health sources

When the Reporter cannot read devices directly, use:

```json
{"storage":{"smart":true,"source":"system","devices":["/dev/sda","/dev/nvme0n1"]}}
```

ATA data is read from root-owned, non-writable smartd attribute logs under `/var/lib/smartmontools`. The log must be fresh and complete. Results are marked `source: smartd` with `observed_at`.

NVMe temperature is read from Linux hwmon `temp1_input` and marked `source: hwmon`. smartd and hwmon are observations rather than a complete disk-health verdict, so `passed` remains unknown.

## History and alerts

Storage trends include average read and write rate, average IOPS, peak busy time, and maximum disk temperature. Invalid readings do not enter averages. Attention warnings include filesystem utilization at 90%, SMART failure, non-zero reallocated or pending sectors, NVMe critical warning bits, temperature at 65°C, and lifetime used at 90%.

Export storage history with `GET /api/export.csv?metrics=storage`. SQLite creates `storage_samples` when the first valid storage sample arrives.
