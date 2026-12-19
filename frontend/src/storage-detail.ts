import type { BlockDevice, Disk, SmartDevice, SystemMetrics } from "./types.ts";
import {
  bytes,
  dateTime,
  escapeHTML,
  icon,
  meter,
  num,
  pct,
  rate,
  temperature,
} from "./format.ts";

function table(labels: string[], rows: string[][], empty: string) {
  const columns = labels
    .map((label) => `<th scope="col">${label}</th>`)
    .join("");
  const body =
    rows
      .map((row) => {
        const cells = row.map(
          (value, index) =>
            `<td class="mono"><span class="storage-label" aria-hidden="true">${labels[index]}</span><div class="storage-value">${value}</div></td>`,
        );
        return `<tr>${cells.join("")}</tr>`;
      })
      .join("") ||
    `<tr><td colspan="${labels.length}" class="table-empty">${empty}</td></tr>`;
  return `<div class="table-scroll"><table class="data-table"><thead><tr>${columns}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function mountRow(disk: Disk) {
  return [
    escapeHTML(disk.mount),
    escapeHTML(disk.fs_type || "—"),
    `${pct(disk.percent, 1)}${meter(disk.percent, disk.percent >= 90 ? "amber" : "")}`,
    `${bytes(disk.used_bytes)} / ${bytes(disk.total_bytes)}`,
    bytes(disk.available_bytes),
    pct(disk.inode_percent, 1),
    `${num(disk.inodes_free)} / ${num(disk.inodes_total)}`,
  ];
}

function blockRow(device: BlockDevice) {
  return [
    escapeHTML(device.name),
    `${rate(device.read_bytes_s)} / ${rate(device.write_bytes_s)}`,
    `${num(device.read_iops, 1)} / ${num(device.write_iops, 1)}`,
    `${num(device.read_latency_ms, 2)} / ${num(device.write_latency_ms, 2)}`,
    pct(device.busy_percent, 1),
    num(device.in_flight),
  ];
}

function smartCard(drive: SmartDevice) {
  const unavailable =
    drive.read_status === "standby" || drive.read_status === "unavailable";
  const alarm =
    drive.passed === false || drive.prefail_now || drive.critical_warning;
  const health = alarm
    ? "健康告警"
    : drive.passed === true
      ? "健康检查通过"
      : "健康状态未知";
  const status =
    drive.read_status === "standby"
      ? "待机，已跳过"
      : drive.read_status === "unavailable"
        ? "不可读取"
        : drive.read_status === "partial"
          ? `仅读取部分指标 · ${health}`
          : drive.source === "hwmon"
            ? "内核传感器 · 仅温度"
            : drive.source === "smartd"
              ? `smartd 记录 · ${dateTime(drive.observed_at)}`
              : health;
  const name = [
    drive.device,
    ...(unavailable ? [] : [drive.protocol, drive.model]),
  ]
    .filter(Boolean)
    .map(escapeHTML)
    .join(" · ");
  const fields = [
    ["温度", temperature(drive.temperature_c)],
    ["通电时间 (h)", num(drive.power_on_hours)],
    ["通电次数", num(drive.power_cycles)],
    ["已消耗寿命", pct(drive.percentage_used)],
    ["可用备用空间", pct(drive.available_spare_percent)],
    ["备用空间阈值", pct(drive.spare_threshold_percent)],
    ["严重告警位", num(drive.critical_warning)],
    ["介质错误", num(drive.media_errors)],
    ["非正常关机", num(drive.unsafe_shutdowns)],
    ["错误日志条目", num(drive.error_log_entries)],
    ["重映射扇区", num(drive.reallocated_sectors)],
    ["待处理扇区", num(drive.pending_sectors)],
    ["不可校正扇区", num(drive.uncorrectable_sectors)],
    ["CRC 错误", num(drive.crc_errors)],
  ];
  const values = fields
    .filter(
      ([, value], index) =>
        (index < 3 && drive.source !== "hwmon") || value !== "—",
    )
    .map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`)
    .join("");
  return `<article class="detail-drive"><h4>${name}<span class="${alarm || drive.read_status === "unavailable" ? "drive-alert" : ""}">${status}</span></h4>${unavailable ? "" : `<dl class="detail-drive-grid">${values}</dl>`}</article>`;
}

export function storageDetails(system: SystemMetrics) {
  const mounts = table(
    [
      "挂载点",
      "类型",
      "使用率",
      "已用 / 总计",
      "可用",
      "inode 使用率",
      "可用 / 总 inode",
    ],
    (system.disks || []).map(mountRow),
    "磁盘数据暂不可读",
  );
  const devices = system.block_devices;
  const smart = system.smart;
  return `<section class="detail-section detail-storage" id="detail-storage" tabindex="-1"><h3>${icon("memory")}磁盘与挂载点</h3>${mounts}
    ${devices ? `<h4>块设备 I/O <span>读取 / 写入</span></h4>${table(["设备", "吞吐量", "IOPS", "平均延迟 (ms)", "忙碌率", "在途 I/O"], devices.map(blockRow), "暂无可读取的块设备")}` : ""}
    ${smart ? `<h4>SMART 磁盘健康 <span>${smart.length} 个设备</span></h4>${smart.map(smartCard).join("") || '<p class="muted">暂无可探测的 SMART 设备</p>'}` : ""}
  </section>`;
}
