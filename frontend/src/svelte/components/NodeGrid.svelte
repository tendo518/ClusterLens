<script lang="ts">
  import type { Host } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import { pct, gpuMemory, statusLabel } from "../lib/format.ts";
  interface Props {
    hosts?: Host[];
    pinned?: string[];
    onOpen: (host: Host) => void;
    onPin: (name: string) => void;
  }
  let { hosts = [], pinned = [], onOpen, onPin }: Props = $props();
  let search = $state("");
  let status = $state("all");
  let filtered = $derived(
    hosts.filter(
      (host) =>
        (status === "all" || host.status === status) &&
        `${host.name} ${host.address} ${host.gpus.map((gpu) => gpu.name).join(" ")}`
          .toLowerCase()
          .includes(search.toLowerCase()),
    ),
  );
</script>

<section id="servers" class="new-section">
  <div class="new-section-heading">
    <div>
      <p class="new-eyebrow">{t("app.servers")}</p>
      <h2>{t("servers.title")} <small>{filtered.length}</small></h2>
    </div>
    <div class="new-filters">
      <input
        placeholder={t("servers.search")}
        aria-label={t("servers.search")}
        bind:value={search}
      /><select bind:value={status} aria-label={t("servers.allStatuses")}>
        <option value="all">{t("servers.allStatuses")}</option><option
          value="online"
        >
          {t("servers.healthy")}
        </option><option value="warning">{t("servers.warning")}</option><option
          value="offline"
        >
          {t("servers.offline")}
        </option><option value="pending">{t("servers.pending")}</option>
      </select>
    </div>
  </div>
  {#if !filtered.length}<div class="new-empty">
      <h3>{t("servers.empty")}</h3>
      <p>{t("servers.emptyHint")}</p>
      <button
        class="new-secondary"
        onclick={() => {
          search = "";
          status = "all";
        }}
      >
        {t("servers.clear")}
      </button>
    </div>{/if}
  <div class="new-node-grid">
    {#each filtered as host}<article
        class={(host.status === "offline" || host.status === "pending"
          ? "offline "
          : "") + (pinned.includes(host.name) ? "pinned" : "")}
      >
        <header>
          <div>
            <button class="new-node-name" onclick={() => onOpen(host)}>
              {host.name}
            </button><small>{host.address}</small>
          </div>
          <div>
            <span class={`new-status ${host.status}`}>
              {statusLabel(host.status)}
            </span><button
              class="new-pin"
              aria-label={pinned.includes(host.name)
                ? t("servers.unpin")
                : t("servers.pin")}
              onclick={() => onPin(host.name)}
            >
              {pinned.includes(host.name) ? "★" : "☆"}
            </button>
          </div>
        </header>
        <div class="new-node-model">
          {host.gpus.length ? host.gpus[0].name : "CPU node"} · {host.gpus
            .length} GPU
        </div>
        <div class="new-gpu-grid">
          {#each host.gpus.slice(0, 8) as gpu}<button
              onclick={() => onOpen(host)}
              title={`${gpu.name} · ${pct(gpu.utilization)}`}
            >
              <small>GPU {gpu.index}</small><strong>
                {pct(gpu.utilization)}
              </strong><span>{gpuMemory(gpu.memory_used_mb)}</span>
            </button>{/each}
        </div>
        <div class="new-node-resources">
          <span>CPU <b>{pct(host.system?.cpu_percent)}</b></span><span>
            {t("detail.memory")} <b>{pct(host.system?.memory_percent)}</b>
          </span><span>
            Disk <b>
              {pct(
                Math.max(
                  ...(host.system?.disks || []).map((disk) => disk.percent),
                  0,
                ),
              )}
            </b>
          </span>
        </div>
        <footer>
          {t("overview.gpuAssociations", {
            count: host.gpus.reduce(
              (sum, gpu) => sum + gpu.processes.length,
              0,
            ),
          })}
          <button onclick={() => onOpen(host)}>{t("servers.details")} →</button>
        </footer>
      </article>{/each}
  </div>
</section>
