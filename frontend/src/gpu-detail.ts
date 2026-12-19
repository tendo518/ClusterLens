import type { GPU, GPUProvider, DCGMMetrics, NVMLMetrics } from "./types.ts";
import { escapeHTML, finite, gpuMemory, meter, num, pct } from "./format.ts";

// Whitelist the public snapshot fields, not arbitrary exporter labels. Ratios
// are already converted to percentages by the collector; never scale again.
const dcgmFields: [keyof DCGMMetrics, string, number?][] = [
  ["sm_active_percent", "SM 活跃率 (%)", 1],
  ["sm_occupancy_percent", "SM 占用率 (%)", 1],
  ["tensor_active_percent", "Tensor 活跃率 (%)", 1],
  ["dram_active_percent", "DRAM 活跃率 (%)", 1],
  ["pcie_rx_bytes_s", "PCIe 接收 (B/s)"],
  ["pcie_tx_bytes_s", "PCIe 发送 (B/s)"],
  ["nvlink_rx_bytes_s", "NVLink 接收 (B/s)"],
  ["nvlink_tx_bytes_s", "NVLink 发送 (B/s)"],
  ["memory_temperature", "显存温度 (°C)", 1],
  ["sm_clock_mhz", "SM 时钟 (MHz)"],
  ["memory_clock_mhz", "显存时钟 (MHz)"],
  ["ecc_sbe_volatile", "ECC SBE（volatile 累计次数）"],
  ["ecc_dbe_volatile", "ECC DBE（volatile 累计次数）"],
  ["xid_last", "最近 XID（错误码）"],
];
function dcgmDetails(metrics: DCGMMetrics | null | undefined) {
  const fields = dcgmFields
    .map(
      ([key, label, digits]) =>
        `<div><dt>${label}</dt><dd>${num(metrics?.[key], digits)}</dd></div>`,
    )
    .join("");
  return `<section class="detail-dcgm"><h4>DCGM 扩展指标 <span>当前快照</span></h4><dl class="detail-dcgm-grid">${fields}</dl><p class="detail-dcgm-note">可用值取决于硬件、权限及 exporter 启用的字段；“—”表示不可读取。仅展示当前快照，不纳入现有历史使用率统计。ECC 为 volatile 累计计数，最近 XID 为错误码，均非采样间隔内次数。</p></section>`;
}
const nvmlFields: [keyof NVMLMetrics, string, number?][] = [
  ["memory_utilization_percent", "显存读写活跃率 (%)", 1],
  ["sm_clock_mhz", "SM 时钟 (MHz)"],
  ["memory_clock_mhz", "显存时钟 (MHz)"],
  ["performance_state", "性能状态"],
  ["pcie_link_gen", "PCIe 代际"],
  ["pcie_link_width", "PCIe 通道数"],
  ["pcie_rx_kb_s", "PCIe 接收 (KB/s)"],
  ["pcie_tx_kb_s", "PCIe 发送 (KB/s)"],
  ["ecc_sbe_volatile", "ECC SBE（volatile 累计次数）"],
  ["ecc_dbe_volatile", "ECC DBE（volatile 累计次数）"],
];
function nvmlDetails(metrics: NVMLMetrics | null | undefined) {
  const fields = nvmlFields
    .map(([key, label, digits]) => {
      const value = metrics?.[key];
      const prefix = key === "performance_state" && finite(value) ? "P" : "";
      return `<div><dt>${label}</dt><dd>${prefix}${num(value, digits)}</dd></div>`;
    })
    .join("");
  return `<section class="detail-nvml"><h4>NVML 扩展指标 <span>当前快照</span></h4><dl class="detail-nvml-grid">${fields}</dl><p class="detail-nvml-note">显存读写活跃率表示采样期间读写显存的时间占比。ECC 为 volatile 累计计数。驱动或硬件不支持的读数显示为“—”。</p></section>`;
}
export function gpuArticle(gpu: GPU, provider?: GPUProvider) {
  return `<article class="detail-gpu"><div class="detail-gpu-header"><strong>GPU ${escapeHTML(gpu.index)} · ${escapeHTML(gpu.name)}</strong><small>${gpu.processes_available === false ? "进程信息不可读取" : `${gpu.processes.length} 条进程记录`}</small></div><div class="detail-gpu-metrics"><div><label>计算使用率</label><b>${pct(gpu.utilization, 1)}</b>${meter(gpu.utilization)}</div><div><label>显存使用率</label><b>${pct(gpu.memory_percent, 1)}</b>${meter(gpu.memory_percent)}</div><div><label>温度 / 功耗</label><b>${num(gpu.temperature)}°C <small>/ ${num(gpu.power_w)} W</small></b><small>功率上限 ${num(gpu.power_limit_w)} W</small></div></div><div class="detail-gpu-info"><span>显存 ${gpuMemory(gpu.memory_used_mb)} / ${gpuMemory(gpu.memory_total_mb)}</span><span>风扇 ${pct(gpu.fan_percent)} · ${escapeHTML(gpu.uuid || "无 UUID")}</span></div>${provider === "dcgm" ? dcgmDetails(gpu.dcgm) : provider === "nvml" ? nvmlDetails(gpu.nvml) : ""}</article>`;
}
