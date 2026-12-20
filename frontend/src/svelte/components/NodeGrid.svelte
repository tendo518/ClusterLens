<script lang="ts">
  import type { Host, HostStatus } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import Icon from "./Icon.svelte";
  import NodeCard from "./NodeCard.svelte";

  interface Props {
    hosts?: Host[];
    pinned?: string[];
    onOpen: (host: Host, gpu?: number) => void;
    onPin: (name: string) => void;
  }
  let { hosts = [], pinned = [], onOpen, onPin }: Props = $props();
  let search = $state("");
  let status = $state<HostStatus | "all">("all");
  let filtered = $derived(
    hosts.filter(
      (host) =>
        (status === "all" || host.status === status) &&
        `${host.name} ${host.address} ${host.gpus.map((gpu) => gpu.name).join(" ")}`
          .toLowerCase()
          .includes(search.trim().toLowerCase()),
    ),
  );
  function clearFilters() {
    search = "";
    status = "all";
  }
</script>

<section id="servers" class="new-section new-servers-section">
  <div class="new-section-heading">
    <div>
      <p class="new-eyebrow">{t("app.servers")}</p>
      <h2>
        {t("servers.title")}
        <small>
          {filtered.length === hosts.length
            ? hosts.length
            : `${filtered.length} / ${hosts.length}`}
        </small>
      </h2>
    </div>
    <div class="new-filters">
      <label class="new-search-field">
        <Icon name="search" size={15} /><input
          placeholder={t("servers.search")}
          aria-label={t("servers.search")}
          bind:value={search}
        />
      </label>
      <select bind:value={status} aria-label={t("servers.allStatuses")}>
        <option value="all">{t("servers.allStatuses")}</option>
        <option value="online">{t("servers.healthy")}</option>
        <option value="warning">{t("servers.warning")}</option>
        <option value="offline">{t("servers.offline")}</option>
        <option value="pending">{t("servers.pending")}</option>
      </select>
      <button
        class="new-clear-filter"
        disabled={!search && status === "all"}
        onclick={clearFilters}
      >
        {t("servers.clear")}
      </button>
    </div>
  </div>
  {#if !filtered.length}
    <div class="new-empty">
      <Icon name="search" size={22} />
      <h3>{t("servers.empty")}</h3>
      <p>{t("servers.emptyHint")}</p>
      <button class="new-secondary" onclick={clearFilters}>
        {t("servers.clear")}
      </button>
    </div>
  {:else}
    <div class="new-node-grid">
      {#each filtered as host (host.name)}<NodeCard
          {host}
          pinned={pinned.includes(host.name)}
          {onOpen}
          {onPin}
        />{/each}
    </div>
  {/if}
</section>
