"""Version 1 node report: the runtime validator and offline schema source.

Unknown fields are ignored, not trusted as host identity. Missing optional metrics
become null, while explicit null lists/strings and coerced numbers are rejected.
Freshness and configured interval are validated with service-provided context.
"""

import uuid
from typing import Annotated

from pydantic import Field, field_validator, model_validator

from .common import WireModel, array, described, integer, invalid, number, text, version
from .gpu import GPUProvider
from .gpu_report import GPU
from .storage import BlockDevice, Disk, SmartDevice

REPORT_VERSION = 1
MAX_REPORT_BYTES = 1024 * 1024


class System(WireModel):
    cpu_percent: number("cpu_percent", 100) = None
    memory_percent: number("memory_percent", 100) = None
    swap_percent: number("swap_percent", 100) = None
    memory_total_bytes: number("memory_total_bytes", 2**60) = None
    memory_used_bytes: number("memory_used_bytes", 2**60) = None
    swap_total_bytes: number("swap_total_bytes", 2**60) = None
    swap_used_bytes: number("swap_used_bytes", 2**60) = None
    uptime_seconds: number("uptime_seconds", 10**12) = None
    cpu_count: number("cpu_count", 65536) = None
    network_rx_bytes_s: number("network_rx_bytes_s", 10**16) = None
    network_tx_bytes_s: number("network_tx_bytes_s", 10**16) = None
    disk_read_bytes_s: number("disk_read_bytes_s", 10**16) = None
    disk_write_bytes_s: number("disk_write_bytes_s", 10**16) = None
    disk_read_iops: number("disk_read_iops", 10**16) = None
    disk_write_iops: number("disk_write_iops", 10**16) = None
    block_device_count: integer("无效的块设备数", 0, 2**31) | None = None
    hostname: text("hostname", 255) = "—"
    os: text("os", 255) = "—"
    kernel: text("kernel", 255) = "—"
    load: array(number("load", 10**9, nullable=False), "load", 3) = Field(
        default_factory=list
    )
    disks: array(Disk, "disks", 256) = Field(default_factory=list)
    block_devices: array(BlockDevice, "block_devices", 128) = Field(
        default_factory=list
    )
    smart: array(SmartDevice, "smart", 32) = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_devices(self):
        if self.block_device_count is not None and self.block_device_count < len(
            self.block_devices
        ):
            invalid("块设备数量小于明细数量")
        if len({d.name for d in self.block_devices}) != len(self.block_devices):
            invalid("块设备名称重复")
        if len({d.device for d in self.smart}) != len(self.smart):
            invalid("SMART 设备名称重复")
        return self

    @model_validator(mode="before")
    @classmethod
    def object_required(cls, value):
        if not isinstance(value, dict) or not value:
            invalid("成功采集的上报必须包含 system")
        return value


INTERVAL_ERROR = "节点 interval 与中心配置不一致，请重新生成配置并部署"
VERSION_ERROR = "上报必须是 version=1 的 JSON 对象"


class Report(WireModel):
    version: version(VERSION_ERROR)
    report_id: Annotated[
        text("report_id", 36), Field(json_schema_extra={"format": "uuid"})
    ]
    collected_at: number("collected_at", 10**12, nullable=False)
    interval: integer(INTERVAL_ERROR, 5, 3600)
    collection_ms: number("collection_ms", 3600000) = None
    error: text("error", 600, nullable=True) = None
    warnings: array(text("warnings", 300), "warnings", 32) = Field(default_factory=list)
    system: described(System | None, "成功采集的上报必须包含 system")
    gpus: array(GPU, "gpus", 128)
    host: text("host", 128, minimum=1)
    gpu_provider: GPUProvider | None = None

    @model_validator(mode="after")
    def metric_source(self):
        if self.gpu_provider != "dcgm" and any(
            gpu.dcgm is not None for gpu in self.gpus
        ):
            invalid("DCGM 指标必须注明 dcgm 采集来源")
        if self.gpu_provider != "nvml" and any(
            gpu.nvml is not None for gpu in self.gpus
        ):
            invalid("NVML 指标必须注明 nvml 采集来源")
        if self.gpu_provider == "nvml":
            ids = [gpu.uuid for gpu in self.gpus if gpu.uuid]
            if len(set(ids)) != len(ids):
                invalid("NVML GPU UUID 重复")
        return self

    @model_validator(mode="before")
    @classmethod
    def object_and_failure(cls, value):
        if not isinstance(value, dict):
            invalid(VERSION_ERROR)
        # Failed collections deliberately discard metrics, even malformed ones.
        # Do not mutate the caller's object or accept a malformed error field.
        if isinstance(value.get("error"), str) and value["error"]:
            value = {**value, "system": None, "gpus": []}
        return value

    @field_validator("report_id")
    @classmethod
    def uuid_string(cls, value):
        try:
            uuid.UUID(value)
        except ValueError:
            invalid("report_id 必须是 UUID")
        # Keep spelling intact: report IDs are opaque deduplication keys.
        return value

    @field_validator("collected_at")
    @classmethod
    def fresh_sample(cls, value, info):
        context = info.context or {}
        if "now" in context and abs(context["now"] - value) > max(
            60, context["interval"] * 2
        ):
            invalid("采样时间过旧或位于未来，请同步节点和中心服务器时钟后重新采样")
        return value

    @field_validator("interval")
    @classmethod
    def configured_interval(cls, value, info):
        context = info.context or {}
        if "interval" in context and value != context["interval"]:
            invalid(INTERVAL_ERROR)
        return value

    @field_validator("system", mode="wrap")
    @classmethod
    def successful_system(cls, value, handler, info):
        if info.data.get("error"):
            return None
        if not isinstance(value, dict) or not value:
            invalid("成功采集的上报必须包含 system")
        return handler(value)

    @field_validator("gpus")
    @classmethod
    def unique_and_bounded(cls, value):
        if len({gpu.index for gpu in value}) != len(value):
            invalid("GPU index 无效或重复")
        if sum(len(gpu.processes) for gpu in value) > 4096:
            invalid("进程数据无效或超过上限")
        return value

    def snapshot(self):
        result = self.model_dump(exclude={"version", "host", "interval"})
        # Additive v1 fields do not change legacy normalized snapshot shapes.
        if self.gpu_provider is None:
            result.pop("gpu_provider", None)
        if self.system:
            for key in (
                "block_devices",
                "smart",
                "block_device_count",
                "disk_read_iops",
                "disk_write_iops",
            ):
                if key not in self.system.model_fields_set:
                    result["system"].pop(key)
            for disk, source in zip(result["system"]["disks"], self.system.disks):
                for key in ("fs_type", "inodes_total", "inodes_free", "inode_percent"):
                    if key not in source.model_fields_set:
                        disk.pop(key)
        for gpu, source in zip(result["gpus"], self.gpus):
            if source.dcgm is None:
                gpu.pop("dcgm", None)
            if source.nvml is None:
                gpu.pop("nvml", None)
            if "processes_available" not in source.model_fields_set:
                gpu.pop("processes_available", None)
        if self.error:
            result["system"], result["gpus"] = {}, []
        return result
