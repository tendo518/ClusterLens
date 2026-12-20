<script lang="ts">
  import type { Host, Overview } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import {
    ago,
    finite,
    gpuProviderLabel,
    num,
    pct,
    shortTime,
  } from "../lib/format.ts";
  import {
    allProcesses,
    available,
    processCoverage,
  } from "../lib/selectors.ts";
  import Icon from "./Icon.svelte";
  import PinnedSection from "./PinnedSection.svelte";

  interface Props {
    overview: Overview;
    pinnedHosts?: Host[];
    connected?: boolean;
    refreshing?: boolean;
    autoRefresh?: boolean;
    clockOffset?: number;
    connectionError?: string;
    onRefresh: () => void;
    onAutoRefresh: (value: boolean) => void;
    onOpenNode: (host: Host, gpu?: number) => void;
    onPin: (name: string) => void;
    onChooseServers: () => void;
  }
  let {
    overview,
    pinnedHosts = [],
    connected = true,
    refreshing = false,
    autoRefresh = true,
    clockOffset = 0,
    connectionError = "",
    onRefresh,
    onAutoRefresh,
    onOpenNode,
    onPin,
    onChooseServers,
  }: Props = $props();
  let online = $derived(overview.hosts.filter(available));
  let gpus = $derived(online.flatMap((host) => host.gpus));
  let measured = $derived(gpus.map((gpu) => gpu.utilization).filter(finite));
  let average = $derived(
    measured.length
      ? measured.reduce((sum, value) => sum + value, 0) / measured.length
      : null,
  );
  let memoryGpus = $derived(
    gpus.filter(
      (gpu) =>
        finite(gpu.memory_used_mb) &&
        finite(gpu.memory_total_mb) &&
        (gpu.memory_total_mb || 0) > 0,
    ),
  );
  let memoryUsed = $derived(
    memoryGpus.reduce((sum, gpu) => sum + (gpu.memory_used_mb || 0), 0),
  );
  let memoryTotal = $derived(
    memoryGpus.reduce((sum, gpu) => sum + (gpu.memory_total_mb || 0), 0),
  );
  let processes = $derived(allProcesses(overview));
  let users = $derived(
    new Set(processes.map((process) => process.user).filter(Boolean)),
  );
  let coverage = $derived(processCoverage(gpus, online));
  let latest = $derived(
    Math.max(0, ...overview.hosts.map((host) => Number(host.checked_at) || 0)),
  );
  let delayed = $derived(
    Boolean(
      autoRefresh &&
      connected &&
      latest &&
      Date.now() / 1000 + clockOffset - latest >
        Math.max(60, overview.interval * 2),
    ),
  );
  let liveLabel = $derived(
    !connected
      ? t("overview.connectionLost")
      : !autoRefresh
        ? t("overview.paused")
        : delayed
          ? t("overview.dataDelayed")
          : overview.collecting
            ? t("overview.collecting")
            : t("overview.live"),
  );
  let normal = $derived(
    overview.hosts.filter((host) => host.status === "online").length,
  );
  let warning = $derived(
    overview.hosts.filter((host) => host.status === "warning").length,
  );
  let offline = $derived(
    overview.hosts.filter((host) => host.status === "offline").length,
  );
  let pending = $derived(
    overview.hosts.filter((host) => host.status === "pending").length,
  );
  const meterWidth = (value: unknown) =>
    Math.min(100, Math.max(0, finite(value) ? value : 0));
</script>

<section id="overview" class="new-section new-overview-section">
  <div class="new-page-heading">
    <div>
      <p class="new-eyebrow">{t("app.monitoring")}</p>
      <h1>{t("overview.title")}</h1>
      <p class="new-page-subtitle">{t("overview.subtitle")}</p>
    </div>
    <div class="new-heading-actions">
      <span
        class={`new-live-badge${!autoRefresh ? " paused" : ""}${delayed ? " delayed" : ""}${!connected ? " disconnected" : ""}`}
      >
        <i></i>{liveLabel}
      </span>
      <label class="new-switch">
        <input
          type="checkbox"
          checked={autoRefresh}
          onchange={(event) =>
            onAutoRefresh((event.currentTarget as HTMLInputElement).checked)}
        /><span></span>{t("app.autoRefresh")}
      </label>
      <button class="new-secondary" disabled={refreshing} onclick={onRefresh}>
        <Icon name="refresh" size={15} />{t("app.refresh")}
      </button>
    </div>
  </div>
  {#if overview.demo}<div class="new-notice new-notice-demo">
      <Icon name="info" size={15} /><span>
        <strong>{t("app.demo")}</strong> · {t("app.demoHint")}
      </span><b>DEMO</b>
    </div>{/if}
  {#if connectionError}<div class="new-notice new-notice-error" role="alert">
      <Icon name="alert" size={15} /><span>{connectionError}</span>
    </div>{/if}
  <div class="new-summary-grid">
    <article>
      <div class="new-summary-top">
        <span>{t("overview.onlineHosts")}</span><Icon name="server" size={16} />
      </div>
      <strong>{online.length}<small> / {overview.hosts.length}</small></strong>
      <div class="new-summary-foot">
        <span class="good-dot"></span>{normal}
        {t("servers.healthy")}
        {warning ? `· ${warning} ${t("servers.warning")}` : ""}<span
          class="bad-dot"
        ></span>{offline}
        {t("servers.offline")}{pending
          ? ` · ${pending} ${t("servers.pending")}`
          : ""}
      </div>
    </article>
    <article>
      <div class="new-summary-top">
        <span>{t("overview.gpuAverage")}</span><Icon name="chip" size={16} />
      </div>
      <strong>{pct(average, 1)}</strong>
      <div class="new-meter">
        <i style={`width:${meterWidth(average)}%`}></i>
      </div>
      <div class="new-summary-foot">
        <b>{measured.filter((value) => value >= 10).length}</b>
        {t("overview.busyGpu", {
          count: measured.filter((value) => value >= 10).length,
          total: gpus.length,
        })}
      </div>
    </article>
    <article>
      <div class="new-summary-top">
        <span>{t("overview.gpuMemory")}</span><Icon name="memory" size={16} />
      </div>
      <strong>
        {memoryTotal ? pct((memoryUsed / memoryTotal) * 100, 1) : "—"}
      </strong>
      <div class="new-meter">
        <i
          style={`width:${meterWidth(memoryTotal ? (memoryUsed / memoryTotal) * 100 : null)}%`}
        ></i>
      </div>
      <div class="new-summary-foot">
        {memoryTotal
          ? `${num(memoryUsed / 1024, 1)} / ${num(memoryTotal / 1024, 0)} GiB`
          : t("overview.noData")}
      </div>
    </article>
    <article>
      <div class="new-summary-top">
        <span>{t("overview.activeUsers")}</span><Icon name="users" size={16} />
      </div>
      <strong>
        {users.size || "—"}<small>
          {coverage.unavailable && processes.length
            ? ` ${t("overview.partial")}`
            : ""}
        </small>
      </strong>
      <div class="new-summary-foot">
        {coverage.unavailable && !processes.length
          ? t("overview.processesUnavailable")
          : `${new Set(processes.map((process) => `${process.host}:${process.pid}`)).size} ${t("overview.processes")}`}
      </div>
    </article>
  </div>
  <div class="new-update-line">
    <span>
      <i class="new-live-dot"></i>{latest
        ? t("overview.lastUpdated", {
            time: `${shortTime(latest)} · ${ago(latest)}`,
          })
        : t("overview.waitingReport")}
    </span><span>
      {overview.mode === "push"
        ? t("overview.collectionPush", { seconds: overview.interval })
        : t("overview.collectionDemo", {
            seconds: overview.interval,
          })}{!autoRefresh ? ` · ${t("overview.paused")}` : ""} · {t(
        "overview.historyRetention",
        { days: overview.retention_days },
      )}
    </span>
  </div>
  <div class="new-quick-grid">
    {#each online.slice(0, 4) as host (host.name)}<button
        class="new-quick-card"
        onclick={() => onOpenNode(host)}
      >
        <span>
          <i class={`new-quick-status ${host.status}`}></i>{host.name}
        </span><b>
          {host.status === "online"
            ? t("servers.healthy")
            : t("servers.warning")}
        </b><small>
          {t("overview.gpuNode", {
            count: host.gpus.length,
            address: host.address,
          })} · {gpuProviderLabel(host.gpu_provider)}
        </small>
      </button>{/each}
  </div>
</section>

<PinnedSection
  hosts={pinnedHosts}
  onOpen={onOpenNode}
  {onPin}
  onChoose={onChooseServers}
/>
