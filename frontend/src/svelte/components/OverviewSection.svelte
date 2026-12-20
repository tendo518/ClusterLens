<script lang="ts">
  import type { Overview, Host } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import { finite, num, pct, ago } from "../lib/format.ts";
  interface Props {
    overview: Overview;
    connected?: boolean;
    autoRefresh?: boolean;
    onRefresh: () => void;
    onAutoRefresh: (value: boolean) => void;
    onOpenNode: (host: Host) => void;
  }
  let {
    overview,
    connected = true,
    autoRefresh = true,
    onRefresh,
    onAutoRefresh,
    onOpenNode,
  }: Props = $props();
  let online = $derived(
    overview.hosts.filter((host) =>
      ["online", "warning"].includes(host.status),
    ),
  );
  let gpus = $derived(online.flatMap((host) => host.gpus));
  let measured = $derived(gpus.map((gpu) => gpu.utilization).filter(finite));
  let average = $derived(
    measured.length
      ? measured.reduce((sum, value) => sum + value, 0) / measured.length
      : null,
  );
  let memoryGpus = $derived(
    gpus.filter(
      (gpu) => finite(gpu.memory_used_mb) && finite(gpu.memory_total_mb),
    ),
  );
  let memoryUsed = $derived(
    memoryGpus.reduce((sum, gpu) => sum + (gpu.memory_used_mb || 0), 0),
  );
  let memoryTotal = $derived(
    memoryGpus.reduce((sum, gpu) => sum + (gpu.memory_total_mb || 0), 0),
  );
  let users = $derived(
    new Set(
      gpus
        .flatMap((gpu) => gpu.processes)
        .map((process) => process.user)
        .filter(Boolean),
    ),
  );
</script>

<section id="overview" class="new-section">
  <div class="new-page-heading">
    <div>
      <p class="new-eyebrow">{t("app.monitoring")}</p>
      <h1>{t("overview.title")}</h1>
    </div>
    <div class="new-heading-actions">
      <label class="new-switch">
        <input
          type="checkbox"
          checked={autoRefresh}
          onchange={(event) =>
            onAutoRefresh((event.currentTarget as HTMLInputElement).checked)}
        /><span></span>{t("app.autoRefresh")}
      </label><button class="new-secondary" onclick={onRefresh}>
        ↻ {t("app.refresh")}
      </button>
    </div>
  </div>
  {#if overview.demo}<div class="new-notice">
      ⓘ <strong>{t("app.demo")}</strong> · {t("app.demoHint")}
    </div>{/if}
  <div class="new-summary-grid">
    <article>
      <span>{t("overview.onlineHosts")}</span><strong>
        {online.length}<small> / {overview.hosts.length}</small>
      </strong><em>
        {overview.hosts.filter((host) => host.status === "online").length}
        {t("servers.healthy")} · {overview.hosts.filter(
          (host) => host.status === "offline",
        ).length}
        {t("servers.offline")}
      </em>
    </article>
    <article>
      <span>{t("overview.gpuAverage")}</span><strong>{pct(average, 1)}</strong>
      <div class="new-meter"><i style={`width:${average || 0}%`}></i></div>
      <em>
        {t("overview.busyGpu", {
          count: measured.filter((value) => value >= 10).length,
          total: gpus.length,
        })}
      </em>
    </article>
    <article>
      <span>{t("overview.gpuMemory")}</span><strong>
        {memoryTotal ? pct((memoryUsed / memoryTotal) * 100, 1) : "—"}
      </strong>
      <div class="new-meter">
        <i
          style={`width:${memoryTotal ? (memoryUsed / memoryTotal) * 100 : 0}%`}
        ></i>
      </div>
      <em>
        {memoryTotal
          ? t("overview.gpuMemoryTotal", {
              used: num(memoryUsed / 1024, 1),
              total: num(memoryTotal / 1024, 0),
            })
          : t("overview.noData")}
      </em>
    </article>
    <article>
      <span>{t("overview.activeUsers")}</span><strong>
        {users.size || "—"}
      </strong><em>
        {t("overview.gpuAssociations", {
          count: gpus.reduce((sum, gpu) => sum + gpu.processes.length, 0),
        })}
      </em>
    </article>
  </div>
  <div class="new-update-line">
    ● {connected
      ? t("overview.lastUpdated", {
          time: ago(
            Math.max(
              0,
              ...overview.hosts.map((host) => Number(host.checked_at) || 0),
            ),
          ),
        })
      : t("app.disconnected")}
    <span>
      {autoRefresh
        ? t("overview.refreshInterval", { seconds: overview.interval })
        : t("overview.paused")}
    </span>
  </div>
  <div class="new-quick-grid">
    {#each online.slice(0, 4) as host}<button
        class="new-quick-card"
        onclick={() => onOpenNode(host)}
      >
        <span>{host.name}</span><b>
          {host.status === "online"
            ? t("servers.healthy")
            : t("servers.warning")}
        </b><small>
          {t("overview.gpuNode", {
            count: host.gpus.length,
            address: host.address,
          })}
        </small>
      </button>{/each}
  </div>
</section>
