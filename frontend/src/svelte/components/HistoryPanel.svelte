<script lang="ts">
  import type { History, HistoryMetric, SeriesKey } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import { pct, rate } from "../lib/format.ts";
  interface Props {
    history?: History | null;
    metric?: HistoryMetric;
    loading?: boolean;
    onMetric: (metric: HistoryMetric) => void;
    onRange: (hours: number) => void;
    onExport: () => void;
  }
  let {
    history = null,
    metric = "compute",
    loading = false,
    onMetric,
    onRange,
    onExport,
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
  let selectedRange = $state(1);
  let values = $derived(history?.points || []);
  let primary = $derived<SeriesKey>(
    metric === "storage"
      ? "disk_read_bytes_s"
      : metric === "memory"
        ? "gpu_memory"
        : "gpu",
  );
  let max = $derived(
    Math.max(1, ...values.map((point) => Number(point[primary]) || 0)),
  );
  function point(value: number | null | undefined, index: number) {
    return `${(index / Math.max(1, values.length - 1)) * 100},${100 - ((Number(value) || 0) / max) * 85}`;
  }
  function selectRange(hours: number) {
    selectedRange = hours;
    onRange(hours);
  }
</script>

<section id="history" class="new-section new-panel">
  <div class="new-panel-heading">
    <div>
      <p class="new-eyebrow">{t("app.history")}</p>
      <h2>{t("overview.resourceTrend")}</h2>
    </div>
    <button class="new-secondary" onclick={onExport}>
      ↓ {t("overview.export")}
    </button>
  </div>
  <div class="new-toolbar">
    <div class="new-segmented">
      {#each ranges as [hours, label]}<button
          class={selectedRange === hours ? "active" : ""}
          onclick={() => selectRange(hours)}
        >
          {label}
        </button>{/each}
    </div>
    <div class="new-segmented">
      {#each metrics as [value, label]}<button
          class={metric === value ? "active" : ""}
          onclick={() => onMetric(value)}
        >
          {label}
        </button>{/each}
    </div>
  </div>
  {#if loading}<div class="new-chart-empty">
      {t("history.loading")}
    </div>{:else if !history || !values.length}<div class="new-chart-empty">
      {t("history.empty")}
    </div>{:else}<div class="new-chart">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none">
        <polyline
          points={values
            .map((item, index) => point(item[primary], index))
            .join(" ")}
        />
      </svg>
      <div class="new-chart-stat">
        <strong>
          {metric === "storage"
            ? rate(history.aggregate.avg_disk_read_bytes_s)
            : pct(
                metric === "memory"
                  ? history.aggregate.avg_gpu_memory
                  : history.aggregate.avg_gpu,
                1,
              )}
        </strong><span>{t("overview.resourceTrend")}</span>
      </div>
    </div>{/if}
</section>
