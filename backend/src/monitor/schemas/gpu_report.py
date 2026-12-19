"""GPU snapshot fields, independent of the node's collection configuration."""

from pydantic import model_validator

from .common import WireModel, array, integer, invalid, number, text


class Process(WireModel):
    pid: integer("无效的进程 PID", 1, 2**31)
    name: text("process name", 2048)
    user: text("process user", 255, nullable=True) = None
    type: text("process type", 32) = "—"
    memory_mb: number("process memory", 10**9) = None

    @model_validator(mode="before")
    @classmethod
    def object_required(cls, value):
        if not isinstance(value, dict):
            invalid("进程数据无效或超过上限")
        return value


class DeviceCounters(WireModel):
    sm_clock_mhz: number("sm_clock_mhz", 10**6) = None
    memory_clock_mhz: number("memory_clock_mhz", 10**6) = None
    ecc_sbe_volatile: integer("无效的 GPU ECC 计数", 0, 2**53 - 1) | None = None
    ecc_dbe_volatile: integer("无效的 GPU ECC 计数", 0, 2**53 - 1) | None = None


class NVMLMetrics(DeviceCounters):
    memory_utilization_percent: number("memory_utilization_percent", 100) = None
    performance_state: integer("无效的 NVML 性能状态", 0, 15) | None = None
    pcie_rx_kb_s: number("pcie_rx_kb_s", 2**32 - 2) = None
    pcie_tx_kb_s: number("pcie_tx_kb_s", 2**32 - 2) = None
    pcie_link_gen: integer("无效的 PCIe 代际", 0, 16) | None = None
    pcie_link_width: integer("无效的 PCIe 通道数", 0, 128) | None = None


class DCGMMetrics(DeviceCounters):
    """Additional current-snapshot telemetry; never replaces utilization/history.

    Ratios have already been converted to percentages by the Node Reporter.
    Missing/unsupported/DCGM blank values are null, not measured zeroes.
    """

    sm_active_percent: number("sm_active_percent", 100) = None
    sm_occupancy_percent: number("sm_occupancy_percent", 100) = None
    tensor_active_percent: number("tensor_active_percent", 100) = None
    dram_active_percent: number("dram_active_percent", 100) = None
    pcie_rx_bytes_s: number("pcie_rx_bytes_s", 10**16) = None
    pcie_tx_bytes_s: number("pcie_tx_bytes_s", 10**16) = None
    nvlink_rx_bytes_s: number("nvlink_rx_bytes_s", 10**16) = None
    nvlink_tx_bytes_s: number("nvlink_tx_bytes_s", 10**16) = None
    memory_temperature: number("memory_temperature", 200) = None
    xid_last: integer("无效的 DCGM XID", 0, 2**31 - 1) | None = None


class GPU(WireModel):
    index: integer("GPU index 无效或重复", 0, 1023)
    name: text("GPU name", 255)
    uuid: text("GPU uuid", 128, nullable=True) = None
    driver: text("driver", 128, nullable=True) = None
    utilization: number("utilization", 100) = None
    memory_percent: number("memory_percent", 100) = None
    fan_percent: number("fan_percent", 100) = None
    memory_used_mb: number("memory_used_mb", 10**9) = None
    memory_total_mb: number("memory_total_mb", 10**9) = None
    temperature: number("temperature", 200) = None
    power_w: number("power_w", 100000) = None
    power_limit_w: number("power_limit_w", 100000) = None
    processes: array(Process, "processes", 4096)
    processes_available: bool = True
    dcgm: DCGMMetrics | None = None
    nvml: NVMLMetrics | None = None

    @model_validator(mode="after")
    def unavailable_processes(self):
        if not self.processes_available and self.processes:
            invalid("不可读取的进程列表不能包含进程")
        return self

    @model_validator(mode="before")
    @classmethod
    def object_required(cls, value):
        if not isinstance(value, dict):
            invalid("GPU index 无效或重复")
        return value
