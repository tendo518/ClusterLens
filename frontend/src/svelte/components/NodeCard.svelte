<script lang="ts">
  import type { Host } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import {
    ago,
    gpuMemory,
    gpuProviderLabel,
    initials,
    pct,
    statusLabel,
  } from "../lib/format.ts";
  import {
    available,
    maxDisk,
    processCount,
    processCoverage,
  } from "../lib/selectors.ts";
  import Icon from "./Icon.svelte";

  interface Props {
    host: Host;
    pinned?: boolean;
    onOpen: (host: Host, gpu?: number) => void;
    onPin: (name: string) => void;
  }
  let { host, pinned = false, onOpen, onPin }: Props = $props();
  let online = $derived(available(host));
  let system = $derived(online ? host.system || {} : {});
  let source = $derived(gpuProviderLabel(host.gpu_provider));
  let model = $derived(
    [...new Set(host.gpus.map((gpu) => gpu.name))].join(" / ") ||
      t("servers.cpuNode"),
  );
  let users = $derived([
    ...new Set(
      host.gpus
        .filter((gpu) => gpu.processes_available !== false)
        .flatMap((gpu) => gpu.processes)
        .map((process) => process.user)
        .filter(Boolean),
    ),
  ] as string[]);
  let coverage = $derived(processCoverage(host.gpus, [host]));
  let activity = $derived(
    coverage.unavailable
      ? processCount(host)
        ? t("servers.knownProcesses", {
            count: processCount(host),
            users: users.length,
          })
        : t("servers.processesUnavailable")
      : t("servers.processSummary", {
          count: processCount(host),
          users: users.length,
        }),
  );
</script>

<article
  class={`new-node-card${online ? "" : " offline"}${pinned ? " pinned" : ""}`}
>
  <header class="new-node-header">
    <div class="new-node-identity">
      <span class="new-node-icon"><Icon name="server" size={16} /></span>
      <div>
        <button class="new-node-name" onclick={() => onOpen(host)}>
          {host.name}
        </button>
        <div class="new-node-address mono">
          {host.address}
          {#if source !== "NVIDIA-SMI"}<span class="new-source-badge">
              {source}
            </span>{/if}
        </div>
      </div>
    </div>
    <div class="new-node-actions">
      <span class={`new-status ${host.status}`}>
        <i></i>{statusLabel(host.status)}
      </span>
      <button
        class={`new-pin${pinned ? " active" : ""}`}
        aria-pressed={pinned}
        aria-label={pinned ? t("servers.unpin") : t("servers.pin")}
        title={pinned ? t("servers.unpin") : t("servers.pin")}
        onclick={() => onPin(host.name)}
      >
        <Icon name="pin" size={15} />
      </button>
    </div>
  </header>

  {#if online}
    <div class="new-node-model">
      <Icon name="chip" size={14} /><span>
        {model}
      </span>{#if host.gpus.length}<b>× {host.gpus.length}</b>{/if}
    </div>
    {#if host.gpus.length}
      <div
        class="new-gpu-grid"
        style={`--gpu-columns:${Math.min(host.gpus.length, 8)}`}
      >
        {#each host.gpus as gpu}
          <button
            class={`new-gpu-tile${(gpu.temperature ?? 0) >= 85 ? " hot" : (gpu.utilization ?? 0) >= 10 ? " busy" : " idle"}`}
            onclick={() => onOpen(host, gpu.index)}
            title={`GPU ${gpu.index} · ${pct(gpu.utilization)} · ${gpuMemory(gpu.memory_used_mb)} / ${gpuMemory(gpu.memory_total_mb)}`}
          >
            <span class="new-gpu-index">GPU {gpu.index}</span>
            <strong>{pct(gpu.utilization)}</strong>
            <small>
              {gpuMemory(gpu.memory_used_mb)} / {gpuMemory(gpu.memory_total_mb)}
            </small>
          </button>
        {/each}
      </div>
    {:else}
      <div class="new-node-offline-state">
        <Icon name="info" size={16} /><span>{t("detail.noGpu")}</span>
      </div>
    {/if}
  {:else}
    <div class="new-node-offline-state">
      <Icon name={host.status === "pending" ? "clock" : "server"} size={17} />
      <div>
        <strong>
          {host.status === "pending"
            ? t("servers.waitingReport")
            : t("servers.nodeOffline")}
        </strong>
        <p title={host.error || ""}>
          {host.error || t("servers.noCurrentData")}
        </p>
        <small>{t("servers.lastSeen", { time: ago(host.last_seen) })}</small>
      </div>
    </div>
  {/if}

  <div class="new-node-resources">
    <div>
      <span>CPU</span><b>{pct(system.cpu_percent, 1)}</b><i>
        <em
          style={`width:${Math.min(100, Math.max(0, Number(system.cpu_percent) || 0))}%`}
        ></em>
      </i>
    </div>
    <div>
      <span>{t("detail.memory")}</span><b>{pct(system.memory_percent, 1)}</b><i>
        <em
          style={`width:${Math.min(100, Math.max(0, Number(system.memory_percent) || 0))}%`}
        ></em>
      </i>
    </div>
    <div>
      <span>{t("servers.disk")}</span><b>{pct(maxDisk(host), 1)}</b><i>
        <em
          style={`width:${Math.min(100, Math.max(0, Number(maxDisk(host)) || 0))}%`}
        ></em>
      </i>
    </div>
  </div>
  {#if host.warnings?.length}
    <div
      class="new-node-warning"
      title={host.warnings.join(" · ")}
      aria-label={host.warnings.join(" · ")}
    >
      <Icon name="alert" size={14} />
      <div class="new-node-warning-list">
        {#each host.warnings.slice(0, 2) as warning}<span>
            {warning}
          </span>{/each}
        {#if host.warnings.length > 2}<small>
            {t("servers.moreWarnings", { count: host.warnings.length - 2 })}
          </small>{/if}
      </div>
    </div>
  {/if}
  <footer class="new-node-footer">
    <div class="new-node-activity">
      {#if online}<span class="new-avatars">
          {#each users.slice(0, 3) as user}<i title={user}>
              {initials(user)}
            </i>{/each}
        </span>{/if}
      <span>
        {online
          ? activity
          : host.status === "pending"
            ? t("servers.waitingReport")
            : t("servers.lastSeen", { time: ago(host.last_seen) })}
      </span>
    </div>
    <button class="new-detail-link" onclick={() => onOpen(host)}>
      {t("servers.details")}
      <Icon name="arrow" size={13} />
    </button>
  </footer>
</article>
