import { $ } from "./dom.ts";
import type { AppState, HistoryAggregate } from "./types.ts";
import { num, pct, dateTime, escapeHTML, rate, temperature } from "./format.ts";
import { createChart, series } from "./charts.ts";

function periodStat(label: string, value: string, note: string) {
  const [amount, unit] = value.split(" ");
  return `<div><div class="period-stat-label">${label}</div><div class="period-stat-value">${amount}${unit ? `<small>${unit}</small>` : ""}</div><div class="period-stat-note">${note}</div></div>`;
}
function periodStats(a: HistoryAggregate, metric: AppState["metric"]) {
  if (metric === "storage") {
    return [
      periodStat(
        "平均读取速率",
        rate(a.avg_disk_read_bytes_s),
        `读取 ${num(a.avg_disk_read_iops, 1)} IOPS`,
      ),
      periodStat(
        "平均写入速率",
        rate(a.avg_disk_write_bytes_s),
        `写入 ${num(a.avg_disk_write_iops, 1)} IOPS`,
      ),
      periodStat(
        "单盘忙碌率峰值",
        pct(a.peak_disk_busy_percent, 1),
        `最高盘温 ${temperature(a.peak_disk_temperature_c)}`,
      ),
    ].join("");
  }
  const memory = metric === "memory";
  return [
    periodStat(
      `时段 ${memory ? "显存" : "GPU"} 均值`,
      `${num(memory ? a.avg_gpu_memory : a.avg_gpu, 1)} %`,
      memory ? "按有效显存容量加权" : `单卡峰值 ${pct(a.peak_gpu)}`,
    ),
    periodStat(
      `时段 ${memory ? "内存" : "CPU"} 均值`,
      `${num(memory ? a.avg_memory : a.avg_cpu, 1)} %`,
      "按节点有效样本平均",
    ),
    periodStat(
      "繁忙 GPU 卡时",
      `${a.samples ? num(a.busy_gpu_hours, 1) : "—"} GPU·h`,
      `采集覆盖率 ${pct(a.coverage, 1)}`,
    ),
  ].join("");
}

const storageLabels = [
  "平均读取",
  "平均写入",
  "平均读 / 写 IOPS",
  "单盘忙碌率峰值",
  "最高盘温",
];
const computeLabels = [
  "GPU 均值 / 峰值",
  "CPU 均值",
  "显存均值",
  "繁忙 GPU 卡时",
  "观测在线率",
];

function usageRow(row: HistoryAggregate & { host: string }, storage: boolean) {
  const values = storage
    ? [
        rate(row.avg_disk_read_bytes_s),
        rate(row.avg_disk_write_bytes_s),
        `${num(row.avg_disk_read_iops, 1)} / ${num(row.avg_disk_write_iops, 1)}`,
        pct(row.peak_disk_busy_percent, 1),
        temperature(row.peak_disk_temperature_c),
      ]
    : [
        `${pct(row.avg_gpu, 1)} / ${pct(row.peak_gpu)}`,
        pct(row.avg_cpu, 1),
        pct(row.avg_gpu_memory, 1),
        row.samples ? num(row.busy_gpu_hours, 2) : "—",
        pct(row.availability, 1),
      ];
  const host = escapeHTML(row.host);
  return `<tr><td><button class="table-link mono" data-open-node="${host}">${host}</button></td>${values.map((value) => `<td class="mono">${value}</td>`).join("")}<td class="mono ${(row.coverage ?? 0) < 50 ? "coverage-low" : ""}">${pct(row.coverage, 1)}</td></tr>`;
}

export function createHistoryView(state: AppState) {
  const renderChart = createChart(state);
  function renderHistory() {
    const h = state.history;
    const storage = state.metric === "storage";
    const { legend } = series[state.metric];
    $("#primary-legend").textContent = legend[0];
    $("#secondary-legend").textContent = legend[1];
    $("#metric-note").textContent = storage
      ? "读写速率与 IOPS 按有效节点样本取平均，覆盖率按节点上报计算。"
      : "繁忙 GPU 卡时按使用率 ≥10% 计算。";
    $("#period-stats").classList.toggle("storage-stats", storage);
    $("#period-stats").innerHTML = periodStats(
      h?.aggregate || {},
      state.metric,
    );
    $("#range-label").textContent = h
      ? `${dateTime(h.start)} — ${dateTime(h.end)}`
      : "";
    const labels = [
      "服务器",
      ...(storage ? storageLabels : computeLabels),
      "采集覆盖率",
    ];
    $("#usage-head").innerHTML = labels
      .map((label) => `<th>${label}</th>`)
      .join("");
    $("#usage-rows").innerHTML = h?.stats?.length
      ? h.stats.map((row) => usageRow(row, storage)).join("")
      : '<tr><td colspan="7" class="table-empty">暂无历史统计，数据会在采集后逐步累积。</td></tr>';
    renderChart();
  }
  return { renderHistory, renderChart };
}
