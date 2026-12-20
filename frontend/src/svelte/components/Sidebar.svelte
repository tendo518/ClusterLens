<script lang="ts">
  import { t } from "../lib/i18n.ts";
  interface Props {
    active?: string;
    hostCount?: number;
    connected?: boolean;
  }
  let {
    active = "overview",
    hostCount = 0,
    connected = true,
  }: Props = $props();
</script>

<aside class="new-sidebar">
  <a class="new-brand" href="#overview">
    <span class="new-brand-mark">C</span><span>
      <strong>ClusterLens</strong><small>SERVER MONITORING</small>
    </span>
  </a>
  <div class="new-workspace">
    <span>CL</span>
    <div>
      <strong>{t("app.workspace")}</strong><small>{t("app.monitoring")}</small>
    </div>
    <i></i>
  </div>
  <nav aria-label={t("app.workspace")}>
    <a class={active === "overview" ? "active" : ""} href="#overview">
      ⌘ <span>{t("app.overview")}</span>
    </a>
    <a class={active === "history" ? "active" : ""} href="#history">
      ⌁ <span>{t("app.history")}</span>
    </a>
    <a class={active === "servers" ? "active" : ""} href="#servers">
      ▤ <span>{t("app.servers")}</span><b>{hostCount || "—"}</b>
    </a>
    <a class={active === "processes" ? "active" : ""} href="#processes">
      ♧ <span>{t("app.processes")}</span>
    </a>
  </nav>
  <div class="new-sidebar-foot">
    <i class={connected ? "" : "offline"}></i>{connected
      ? t("app.connected")
      : t("app.disconnected")}
  </div>
</aside>
