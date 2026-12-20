<script lang="ts">
  import type { Host } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import Icon from "./Icon.svelte";
  import NodeCard from "./NodeCard.svelte";
  interface Props {
    hosts?: Host[];
    onOpen: (host: Host, gpu?: number) => void;
    onPin: (name: string) => void;
    onChoose: () => void;
  }
  let { hosts = [], onOpen, onPin, onChoose }: Props = $props();
</script>

<section id="pinned-servers" class="new-section new-pinned-section">
  <div class="new-section-heading">
    <div>
      <p class="new-eyebrow">
        <Icon name="pin" size={12} />
        {t("overview.pinned")}
      </p>
      <h2>{t("overview.pinned")} <small>{hosts.length}</small></h2>
    </div>
    <button class="new-secondary new-button-small" onclick={onChoose}>
      {t("overview.chooseServers")}
      <Icon name="arrow" size={13} />
    </button>
  </div>
  {#if hosts.length}
    <div class="new-node-grid new-pinned-grid">
      {#each hosts as host (host.name)}<NodeCard
          {host}
          pinned={true}
          {onOpen}
          {onPin}
        />{/each}
    </div>
  {:else}
    <div class="new-pinned-empty">
      <Icon name="pin" size={18} /><span>
        {t("overview.pinnedHint")}
      </span><button class="new-link-button" onclick={onChoose}>
        {t("overview.chooseServers")}
      </button>
    </div>
  {/if}
</section>
