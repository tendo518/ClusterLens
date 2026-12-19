"""Read-only storage probes. Restrict SMART targets to local whole devices."""

from typing import Annotated, Literal

from pydantic import ConfigDict, Field, model_validator

from .common import WireModel, integer, invalid, number, text

SMART_DEVICE = r"^/dev/((sd|hd|vd|xvd)[a-z]{1,3}|nvme[0-9]{1,4}(n[0-9]{1,6})?)$"
STORAGE_CONFIG_ERROR = "存储采集配置无效"
STORAGE_PROBES = ("block_io", "smartctl", "smartd", "nvme_hwmon")


class StorageConfig(WireModel):
    model_config = ConfigDict(extra="forbid")

    smart: bool = False
    source: Literal["smartctl", "system"] = "smartctl"
    devices: list[Annotated[str, Field(pattern=SMART_DEVICE)]] = Field(
        default_factory=list, max_length=32
    )
    timeout: integer(STORAGE_CONFIG_ERROR, 1, 20) = 5

    @model_validator(mode="after")
    def validate_devices(self):
        if len(set(self.devices)) != len(self.devices) or (
            self.devices and not self.smart
        ):
            invalid(STORAGE_CONFIG_ERROR)
        return self


class BlockDevice(WireModel):
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_!.-]{0,63}$")
    read_bytes_s: number("read_bytes_s", 10**16) = None
    write_bytes_s: number("write_bytes_s", 10**16) = None
    read_iops: number("read_iops", 10**16) = None
    write_iops: number("write_iops", 10**16) = None
    read_latency_ms: number("read_latency_ms", 2**32) = None
    write_latency_ms: number("write_latency_ms", 2**32) = None
    busy_percent: number("busy_percent", 100) = None
    in_flight: integer("无效的在途 I/O 数量", 0, 2**32 - 1) | None = None


SmartCounter = integer("无效的 SMART 计数", 0, 2**53 - 1) | None
SmartPercent = integer("无效的 SMART 百分比", 0, 100) | None


class SmartDevice(WireModel):
    device: str = Field(pattern=SMART_DEVICE)
    read_status: Literal["ok", "partial", "standby", "unavailable"]
    source: Literal["smartctl", "smartd", "hwmon"] | None = None
    observed_at: number("observed_at", 10**12) = None
    model: text("model", 128, nullable=True) = None
    protocol: text("protocol", 128, nullable=True) = None
    passed: bool | None = None
    prefail_now: bool | None = None
    temperature_c: integer("无效的 SMART 温度", -80, 200) | None = None
    power_on_hours: SmartCounter = None
    power_cycles: SmartCounter = None
    reallocated_sectors: SmartCounter = None
    pending_sectors: SmartCounter = None
    uncorrectable_sectors: SmartCounter = None
    crc_errors: SmartCounter = None
    percentage_used: integer("无效的 SSD 寿命消耗值", 0, 255) | None = None
    available_spare_percent: SmartPercent = None
    spare_threshold_percent: SmartPercent = None
    critical_warning: integer("无效的 NVMe 告警位", 0, 255) | None = None
    media_errors: SmartCounter = None
    unsafe_shutdowns: SmartCounter = None
    error_log_entries: SmartCounter = None

    @model_validator(mode="after")
    def no_stale_metrics(self):
        if self.source in ("hwmon", "smartd") and self.passed is not None:
            invalid("系统传感器与属性日志不提供 SMART 健康判断")
        if self.source == "smartd" and self.observed_at is None:
            invalid("smartd 数据需要采集时间")
        if self.read_status in ("standby", "unavailable") and any(
            getattr(self, k) is not None
            for k in self.model_fields_set - {"device", "read_status"}
        ):
            invalid("不可读取的 SMART 设备不能包含指标")
        return self


class Disk(WireModel):
    mount: text("mount", 1024)
    total_bytes: number("total_bytes", 2**60, nullable=False)
    used_bytes: number("used_bytes", 2**60, nullable=False)
    available_bytes: number("available_bytes", 2**60, nullable=False)
    percent: number("percent", 100, nullable=False)
    fs_type: text("fs_type", 64, nullable=True) = None
    inodes_total: integer("无效的 inode 数量", 0, 2**60) | None = None
    inodes_free: integer("无效的 inode 数量", 0, 2**60) | None = None
    inode_percent: number("inode_percent", 100) = None

    @model_validator(mode="after")
    def check_inodes(self):
        if (
            self.inodes_free is not None
            and self.inodes_total is not None
            and self.inodes_free > self.inodes_total
        ):
            invalid("空闲 inode 不能超过总数")
        return self

    @model_validator(mode="before")
    @classmethod
    def object_required(cls, value):
        if not isinstance(value, dict) or not value:
            invalid("无效的 disk")
        return value
