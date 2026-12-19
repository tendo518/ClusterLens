import { $, $$ } from "./dom.ts";
import type { AppState, Host } from "./types.ts";
import { gpuArticle } from "./gpu-detail.ts";
import { storageDetails } from "./storage-detail.ts";
import { available, processCoverage } from "./selectors.ts";
import { processRow } from "./processes.ts";
import {
  escapeHTML,
  statusBadge,
  dateTime,
  icon,
  pct,
  num,
  bytes,
  uptime,
  shortTime,
  finite,
  gpuProviderLabel,
  rate,
} from "./format.ts";

function systemDetails(host: Host) {
  const system = host.system || {};
  const fact = (label: string, value: unknown) =>
    `<div><dt>${label}</dt><dd>${escapeHTML(value)}</dd></div>`;
  const systemStat = (label: string, value: string, sub: string) =>
    `<div class="detail-system-stat"><span class="label">${label}</span><strong>${value}</strong><small>${sub}</small></div>`;
  return `<section class="detail-section">
  <h3>${icon("server")}系统运行状态</h3>
  <div class="detail-system-grid">
    ${systemStat("CPU 使用率", pct(system.cpu_percent, 1), `${num(system.cpu_count)} 逻辑核心`)}
    ${systemStat("内存使用率", pct(system.memory_percent, 1), `${bytes(system.memory_used_bytes)} / ${bytes(system.memory_total_bytes)}`)}
    ${systemStat("运行时间", finite(system.uptime_seconds) ? `${Math.floor(system.uptime_seconds / 86400)} <small>天</small>` : "—", uptime(system.uptime_seconds))}
    ${systemStat("网络接收 / 秒", bytes(system.network_rx_bytes_s), `发送 ${rate(system.network_tx_bytes_s)}`)}
    ${systemStat("磁盘读取 / 秒", bytes(system.disk_read_bytes_s), `写入 ${rate(system.disk_write_bytes_s)}`)}
    ${systemStat("Swap 使用率", pct(system.swap_percent, 1), `${bytes(system.swap_used_bytes)} / ${bytes(system.swap_total_bytes)}`)}
  </div>
  <dl class="detail-facts">
    ${fact("操作系统", system.os || "—")}
    ${fact("内核", system.kernel || "—")}
    ${fact("系统负载 1/5/15m", (system.load || []).map((v) => num(v, 2)).join(" / "))}
    ${fact("采集耗时", `${num(host.collection_ms)} ms`)}
    ${fact("最近更新", shortTime(host.checked_at))}
    ${fact("GPU 驱动", host.gpus[0]?.driver || "—")}
    ${fact("GPU 采集", gpuProviderLabel(host.gpu_provider))}
  </dl>
</section>`;
}

function processDetails(host: Host, selected: string) {
  const selectedGpus = host.gpus.filter(
    (g) => selected === "" || String(g.index) === selected,
  );
  const coverage = processCoverage(selectedGpus, [host]);
  const processes = selectedGpus.flatMap((g) =>
    (g.processes_available === false ? [] : g.processes).map((p) => ({
      ...p,
      host: host.name,
      gpu: g.index,
      capacity: g.memory_total_mb,
    })),
  );
  const processEmpty = coverage.unavailable
    ? `${coverage.readable ? "部分 GPU " : ""}进程信息不可读取，无法确认完整进程活动。`
    : "暂无可读取的 GPU 进程";
  return `<section class="detail-section" id="detail-processes" tabindex="-1"><h3>${icon("users")}GPU 进程 <select id="detail-gpu-filter" aria-label="按 GPU 筛选进程"><option value="">全部 GPU</option>${host.gpus.map((g) => `<option value="${escapeHTML(g.index)}" ${String(g.index) === selected ? "selected" : ""}>GPU ${escapeHTML(g.index)}</option>`).join("")}</select></h3>${coverage.unavailable && processes.length ? `<p class="detail-process-coverage">已知 ${processes.length} 条进程记录（部分可读）；部分 GPU 进程信息不可读取。</p>` : ""}<div class="table-scroll"><table class="data-table"><thead><tr><th>用户</th><th>GPU</th><th>PID</th><th>进程</th><th>类型</th><th>显存占用</th></tr></thead><tbody>${processes.length ? processes.map((p) => processRow(p, true)).join("") : `<tr><td colspan="6" class="table-empty">${processEmpty}</td></tr>`}</tbody></table></div></section>`;
}

function currentDetails(host: Host, selected: string) {
  return `<div class="detail-jumps" role="group" aria-label="定位节点指标">
    <button class="table-link" data-detail-jump="detail-gpus">GPU 逐卡状态</button>
    <button class="table-link" data-detail-jump="detail-processes">GPU 进程</button>
    <button class="table-link" data-detail-jump="detail-storage">磁盘与挂载点</button>
  </div>
  ${systemDetails(host)}
  <section class="detail-section" id="detail-gpus" tabindex="-1"><h3>${icon("chip")}GPU 逐卡状态 <span class="count-badge">${host.gpus.length}</span></h3>${host.gpus.length ? host.gpus.map((g) => gpuArticle(g, host.gpu_provider)).join("") : '<p class="muted">未检测到 GPU，或 GPU 指标不可读取。请检查节点的 GPU 驱动与采集服务。</p>'}</section>
  ${processDetails(host, selected)}
  ${storageDetails(host.system || {})}`;
}

export function createDetailView(
  state: AppState,
  pinButton: (name: string, labeled?: boolean) => string,
) {
  function openDetail(name: string, gpu = "") {
    if (!state.overview?.hosts.some((h) => h.name === name)) return;
    state.detail = name;
    state.detailGpu = String(gpu);
    renderDetail();
    if (!$<HTMLDialogElement>("#node-dialog").open)
      $<HTMLDialogElement>("#node-dialog").showModal();
    $<HTMLDialogElement>("#node-dialog").scrollTop = 0;
  }
  function renderDetail() {
    const host = state.overview?.hosts.find((h) => h.name === state.detail);
    if (!host) return;
    const focused = document.activeElement;
    const focusedPin = focused?.closest<HTMLElement>(
      "#node-detail [data-pin-node]",
    )?.dataset.pinNode;
    const focusedId = focused?.closest("#node-detail") ? focused.id : "";
    const good = available(host),
      scroll = $<HTMLDialogElement>("#node-dialog").scrollTop;
    $("#node-detail").innerHTML =
      `<div class="detail-heading"><div class="detail-title-row"><h2 id="detail-title">${escapeHTML(host.name)} ${statusBadge(host.status)}</h2>${pinButton(host.name, true)}</div><p><span class="mono">${escapeHTML(host.address)}</span> · ${escapeHTML(host.groups.join(" / "))}</p></div>
  ${host.warnings?.length ? `<div class="detail-warnings">${host.warnings.map((w) => `<p>${escapeHTML(w)}</p>`).join("")}</div>` : ""}
  ${
    !good
      ? `<div class="detail-offline"><h3>${host.status === "pending" ? "正在等待采集" : "节点当前离线"}</h3><p>${escapeHTML(host.error || "采集结果将在连接成功后自动显示。")}</p><p>最近成功采集：${dateTime(host.last_seen)}</p><p>不会将离线节点的历史指标作为当前状态展示。</p></div>`
      : currentDetails(host, state.detailGpu)
  }
  ${good ? '<p class="detail-caption">进程类型　C = 计算 / G = 图形 / C+G = 计算与图形</p>' : ""}`;
    // A node may go offline while this filter has focus; the replacement
    // offline inspector intentionally has no filter to restore.
    const control = focusedId
      ? document.getElementById(focusedId)
      : focusedPin
        ? $$("#node-detail [data-pin-node]").find(
            (button) => button.dataset.pinNode === focusedPin,
          )
        : null;
    control?.focus({ preventScroll: true });
    $<HTMLDialogElement>("#node-dialog").scrollTop = scroll;
  }
  return { openDetail, renderDetail };
}
