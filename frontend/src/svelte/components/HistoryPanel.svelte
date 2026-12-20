<script lang="ts">
  import type {
    History,
    HistoryMetric,
    Host,
    SeriesKey,
    TimeRange,
  } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import {
    dateInput,
    dateTime,
    finite,
    num,
    pct,
    rate,
    temperature,
  } from "../lib/format.ts";
  import Icon from "./Icon.svelte";

  interface Props {
    history?: History | null;
    hosts?: Host[];
    metric?: HistoryMetric;
    selectedRange?: number;
    historyHost?: string;
    customRange?: TimeRange | null;
    loading?: boolean;
    error?: string;
    onMetric: (metric: HistoryMetric) => void;
    onRange: (range: {
      hours?: number;
      custom?: TimeRange | null;
      host?: string;
    }) => void;
    onExport: () => void;
    onOpenHost?: (name: string) => void;
  }
  let {
    history = null,
    hosts = [],
    metric = "compute",
    selectedRange = 1,
    historyHost = "",
    customRange = null,
    loading = false,
    error = "",
    onMetric,
    onRange,
    onExport,
    onOpenHost = () => {},
  }: Props = $props();
  const ranges: [number, string][] = [
    [1, t("history.lastHour")],
    [6, t("history.hours", { hours: 6 })],
    [24, t("history.hours", { hours: 24 })],
    [168, t("history.days", { days: 7 })],
  ];
  const metrics: [HistoryMetric, string][] = [
    ["compute", t("history.compute")],
    ["memory", t("history.memory")],
    ["storage", t("history.storage")],
  ];
  let customOpen = $state(false);
  let customStart = $state(dateInput(new Date(Date.now() - 3600000)));
  let customEnd = $state(dateInput(new Date()));
  $effect(() => {
    if (customRange) {
      customOpen = true;
      customStart = dateInput(new Date(customRange.start * 1000));
      customEnd = dateInput(new Date(customRange.end * 1000));
    }
  });
  let hoverIndex = $state<number | null>(null);
  let values = $derived(history?.points || []);
  let seriesKeys = $derived<[SeriesKey, SeriesKey]>(
    metric === "storage"
      ? ["disk_read_bytes_s", "disk_write_bytes_s"]
      : metric === "memory"
        ? ["gpu_memory", "memory"]
        : ["gpu", "cpu"],
  );
  let legends = $derived(
    metric === "storage"
      ? [t("history.read"), t("history.write")]
      : metric === "memory"
        ? [t("history.gpuMemory"), t("history.systemMemory")]
        : ["GPU", "CPU"],
  );
  let max = $derived(
    metric === "storage"
      ? Math.max(
          4,
          ...values.flatMap((point) =>
            seriesKeys.map((key) => Number(point[key]) || 0),
          ),
        )
      : 100,
  );
  const x = (ts: number) =>
    history
      ? 72 +
        ((ts - history.start) / Math.max(1, history.end - history.start)) * 900
      : 72;
  const y = (value: unknown) =>
    22 + 230 * (1 - Math.min(1, Math.max(0, finite(value) ? value / max : 0)));
  function segments(key: SeriesKey) {
    const output: [number, number][][] = [];
    let current: [number, number][] = [];
    for (const point of values) {
      if (finite(point[key])) current.push([x(point.ts), y(point[key])]);
      else if (current.length) {
        output.push(current);
        current = [];
      }
    }
    if (current.length) output.push(current);
    return output;
  }
  function path(points: [number, number][]) {
    return points
      .map(
        ([a, b], index) =>
          `${index ? "L" : "M"}${a.toFixed(1)},${b.toFixed(1)}`,
      )
      .join(" ");
  }
  function hover(event: MouseEvent) {
    if (!history || !values.length) return;
    const rect = (event.currentTarget as SVGSVGElement).getBoundingClientRect();
    const ratio = Math.min(
      1,
      Math.max(0, (event.clientX - rect.left) / rect.width),
    );
    hoverIndex = Math.min(
      values.length - 1,
      Math.max(0, Math.round(ratio * (values.length - 1))),
    );
  }
  function applyCustom() {
    const start = new Date(customStart).getTime() / 1000;
    const end = new Date(customEnd).getTime() / 1000;
    if (
      !Number.isFinite(start) ||
      !Number.isFinite(end) ||
      start >= end ||
      end - start > 31 * 86400
    )
      return;
    customOpen = true;
    onRange({ custom: { start, end }, host: historyHost });
  }
  function selectPreset(hours: number) {
    customOpen = false;
    onRange({ hours, custom: null, host: historyHost });
  }
  function changeHost(value: string) {
    onRange({ host: value, custom: customRange, hours: selectedRange });
  }
  let hoverPoint = $derived(hoverIndex == null ? null : values[hoverIndex]);
  let aggregate = $derived(history?.aggregate || {});
  let storage = $derived(metric === "storage");
  let stats = $derived(
    storage
      ? [
          [
            t("history.averageRead"),
            rate(aggregate.avg_disk_read_bytes_s),
            `${num(aggregate.avg_disk_read_iops, 1)} IOPS`,
          ],
          [
            t("history.averageWrite"),
            rate(aggregate.avg_disk_write_bytes_s),
            `${num(aggregate.avg_disk_write_iops, 1)} IOPS`,
          ],
          [
            t("history.peakBusy"),
            pct(aggregate.peak_disk_busy_percent, 1),
            `${t("history.peakTemperature")} ${temperature(aggregate.peak_disk_temperature_c)}`,
          ],
        ]
      : [
          [
            t(
              metric === "memory"
                ? "history.periodGpuMemory"
                : "history.periodGpu",
            ),
            `${num(metric === "memory" ? aggregate.avg_gpu_memory : aggregate.avg_gpu, 1)} %`,
            metric === "memory"
              ? t("history.weightedMemory")
              : `${t("history.singleGpuPeak")} ${pct(aggregate.peak_gpu)}`,
          ],
          [
            t(
              metric === "memory"
                ? "history.periodSystemMemory"
                : "history.periodCpu",
            ),
            `${num(metric === "memory" ? aggregate.avg_memory : aggregate.avg_cpu, 1)} %`,
            t("history.nodeAverage"),
          ],
          [
            t("history.busyGpuHours"),
            `${aggregate.samples ? num(aggregate.busy_gpu_hours, 1) : "—"} GPU·h`,
            `${t("history.coverage")} ${pct(aggregate.coverage, 1)}`,
          ],
        ],
  );
</script>

<section id="history" class="new-section new-panel new-history-panel">
  <div class="new-panel-heading">
    <div>
      <p class="new-eyebrow">
        <Icon name="chart" size={12} />
        {t("app.history")}
      </p>
      <h2>{t("overview.resourceTrend")}</h2>
    </div>
    <button
      class="new-secondary"
      disabled={!history || loading}
      onclick={onExport}
    >
      <Icon name="download" size={14} />{t("overview.export")}
    </button>
  </div>
  <div class="new-history-toolbar">
    <div class="new-segmented" aria-label={t("history.rangeLabel")}>
      {#each ranges as [hours, label]}<button
          class={!customOpen && selectedRange === hours ? "active" : ""}
          aria-pressed={!customOpen && selectedRange === hours}
          onclick={() => selectPreset(hours)}
        >
          {label}
        </button>{/each}<button
        class={customOpen ? "active" : ""}
        aria-expanded={customOpen}
        onclick={() => (customOpen = !customOpen)}
      >
        {t("history.custom")}
      </button>
    </div>
    <label class="new-history-host">
      {t("history.allServers")}<select
        value={historyHost}
        onchange={(event) =>
          changeHost((event.currentTarget as HTMLSelectElement).value)}
      >
        <option value="">
          {t("history.allServers")}
        </option>{#each hosts as host}<option value={host.name}>
            {host.name}
          </option>{/each}
      </select>
    </label>
  </div>
  {#if customOpen}<form
      class="new-custom-range"
      onsubmit={(event) => {
        event.preventDefault();
        applyCustom();
      }}
    >
      <label>
        {t("history.start")}<input
          type="datetime-local"
          bind:value={customStart}
          required
        />
      </label><span>→</span><label>
        {t("history.end")}<input
          type="datetime-local"
          bind:value={customEnd}
          required
        />
      </label><button class="new-secondary new-button-small">
        {t("history.apply")}
      </button><small>{t("history.upTo")}</small>
    </form>{/if}
  <div class="new-metric-toolbar">
    <div class="new-segmented">
      {#each metrics as [value, label]}<button
          class={metric === value ? "active" : ""}
          aria-pressed={metric === value}
          onclick={() => onMetric(value)}
        >
          {label}
        </button>{/each}
    </div>
    <div class="new-chart-legend">
      <span><i class="legend-dot primary"></i>{legends[0]}</span><span>
        <i class="legend-dot secondary"></i>{legends[1]}
      </span>
    </div>
  </div>
  {#if error}<div class="new-inline-error" role="alert">
      <Icon name="alert" size={14} />{error}
    </div>{/if}
  <div class="new-chart-layout">
    {#if loading}<div class="new-chart-empty">
        <span class="new-spinner"></span>{t("history.loading")}
      </div>{:else if !history || !values.some( (point) => seriesKeys.some( (key) => finite(point[key]) ) )}<div
        class="new-chart-empty"
      >
        <Icon name="chart" size={23} /><strong>
          {t("history.empty")}
        </strong><small>{t("history.emptyHint")}</small>
      </div>{:else}<div class="new-chart-wrap">
        <svg
          class="new-trend-chart"
          viewBox="0 0 1000 280"
          role="img"
          aria-label={t("history.chartLabel")}
          onmousemove={hover}
          onmouseleave={() => (hoverIndex = null)}
        >
          <defs>
            <linearGradient id="new-chart-fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" class="new-chart-fill-start" />
              <stop offset="100%" class="new-chart-fill-end" />
            </linearGradient>
          </defs>
          {#each [0, 25, 50, 75, 100] as tick}<line
              class="new-chart-grid"
              x1="72"
              x2="972"
              y1={y(metric === "storage" ? (max * tick) / 100 : tick)}
              y2={y(metric === "storage" ? (max * tick) / 100 : tick)}
            /><text
              class="new-chart-axis"
              x="62"
              y={y(metric === "storage" ? (max * tick) / 100 : tick) + 4}
              text-anchor="end"
            >
              {metric === "storage" ? rate((max * tick) / 100) : `${tick}%`}
            </text>{/each}{#each segments(seriesKeys[1]) as line}<path
              class="new-chart-secondary"
              d={path(line)}
            />{/each}{#each segments(seriesKeys[0]) as line}<path
              class="new-chart-area"
              d={`${path(line)} L${line[line.length - 1][0].toFixed(1)},252 L${line[0][0].toFixed(1)},252 Z`}
            /><path
              class="new-chart-primary"
              d={path(line)}
            />{/each}{#each [0, 1, 2, 3, 4] as index}<text
              class="new-chart-axis"
              x={72 + index * 225}
              y="274"
              text-anchor={index === 0
                ? "start"
                : index === 4
                  ? "end"
                  : "middle"}
            >
              {history
                ? new Date(
                    (history.start +
                      ((history.end - history.start) * index) / 4) *
                      1000,
                  ).toLocaleTimeString(undefined, {
                    hour: "2-digit",
                    minute: "2-digit",
                    hour12: false,
                  })
                : ""}
            </text>{/each}{#if hoverPoint}<line
              class="new-chart-hover"
              x1={x(hoverPoint.ts)}
              x2={x(hoverPoint.ts)}
              y1="20"
              y2="252"
            /><circle
              class="new-chart-dot"
              cx={x(hoverPoint.ts)}
              cy={y(hoverPoint[seriesKeys[0]])}
              r="4"
            />{/if}
        </svg>{#if hoverPoint}<div
            class="new-chart-tooltip"
            style={`left:${Math.min(82, Math.max(8, x(hoverPoint.ts) / 10 - 5))}%`}
          >
            <strong>{dateTime(hoverPoint.ts)}</strong><span>
              {legends[0]}
              <b>
                {storage
                  ? rate(hoverPoint[seriesKeys[0]])
                  : pct(hoverPoint[seriesKeys[0]], 1)}
              </b>
            </span><span>
              {legends[1]}
              <b>
                {storage
                  ? rate(hoverPoint[seriesKeys[1]])
                  : pct(hoverPoint[seriesKeys[1]], 1)}
              </b>
            </span>
          </div>{/if}
      </div>{/if}
    <div class="new-period-stats">
      {#each stats as stat}<div>
          <span>{stat[0]}</span><strong>{stat[1]}</strong><small>
            {stat[2]}
          </small>
        </div>{/each}
    </div>
  </div>
  <div class="new-history-caption">
    <Icon name="info" size={13} /><span>
      {storage ? t("history.storageNote") : t("history.computeNote")}
      {history ? `${dateTime(history.start)} — ${dateTime(history.end)}` : ""}
    </span>
  </div>
  <details class="new-usage-details">
    <summary>
      <span>
        {t("history.nodeStats")}
        {history
          ? `· ${dateTime(history.start)} — ${dateTime(history.end)}`
          : ""}
      </span><span>{t("history.expand")}</span>
    </summary>
    <div class="new-table-wrap">
      <table class="new-table new-stats-table">
        <thead>
          <tr>
            <th>{t("history.server")}</th>{#if storage}<th>
                {t("history.averageRead")}
              </th><th>{t("history.averageWrite")}</th><th>IOPS</th><th>
                {t("history.peakBusy")}
              </th><th>{t("history.peakTemperature")}</th>{:else}<th>
                {t("history.gpuAvgPeak")}
              </th><th>{t("history.cpuAvg")}</th><th>
                {t("history.memoryAvg")}
              </th><th>{t("history.busyGpuHours")}</th><th>
                {t("history.availability")}
              </th>{/if}<th>{t("history.coverage")}</th>
          </tr>
        </thead><tbody>
          {#if history?.stats?.length}{#each history.stats as row}<tr>
                <td>
                  <button
                    class="new-table-link"
                    onclick={() => onOpenHost(row.host)}
                  >
                    {row.host}
                  </button>
                </td>{#if storage}<td>{rate(row.avg_disk_read_bytes_s)}</td><td>
                    {rate(row.avg_disk_write_bytes_s)}
                  </td><td>
                    {num(row.avg_disk_read_iops, 1)} / {num(
                      row.avg_disk_write_iops,
                      1,
                    )}
                  </td><td>{pct(row.peak_disk_busy_percent, 1)}</td><td>
                    {temperature(row.peak_disk_temperature_c)}
                  </td>{:else}<td>
                    {pct(row.avg_gpu, 1)} / {pct(row.peak_gpu)}
                  </td><td>{pct(row.avg_cpu, 1)}</td><td>
                    {pct(row.avg_gpu_memory, 1)}
                  </td><td>
                    {row.samples ? num(row.busy_gpu_hours, 2) : "—"}
                  </td><td>{pct(row.availability, 1)}</td>{/if}<td
                  class={(row.coverage || 0) < 50 ? "coverage-low" : ""}
                >
                  {pct(row.coverage, 1)}
                </td>
              </tr>{/each}{:else}<tr>
              <td colspan="8" class="new-table-empty">
                {t("history.noStats")}
              </td>
            </tr>{/if}
        </tbody>
      </table>
    </div>
  </details>
</section>
