<script lang="ts">
  import { t } from "../lib/i18n.ts";
  import Icon from "./Icon.svelte";
  interface Props {
    active?: string;
    hostCount?: number;
    connected?: boolean;
    demo?: boolean;
    brand?: {
      mark: string;
      name: string;
      subtitle: string;
      workspace: string;
      workspaceSubtitle: string;
      avatar: string;
    };
  }
  let {
    active = "overview",
    hostCount = 0,
    connected = true,
    demo = false,
    brand = {
      mark: "C",
      name: "ClusterLens",
      subtitle: "SERVER MONITORING",
      workspace: "Workspace",
      workspaceSubtitle: "Infrastructure",
      avatar: "CL",
    },
  }: Props = $props();
</script>

<aside class="new-sidebar">
  <a
    class="new-brand"
    href="#overview"
    aria-label={`${brand.name} ${t("app.overview")}`}
  >
    <span class="new-brand-mark">{brand.mark}</span><span>
      <strong>{brand.name}</strong><small>{brand.subtitle}</small>
    </span>
  </a>
  <div class="new-workspace">
    <span>{brand.avatar}</span>
    <div>
      <strong>{brand.workspace}</strong><small>{brand.workspaceSubtitle}</small>
    </div>
    <i class={connected ? "" : "offline"}></i>
  </div>
  <div class="new-nav-label">{t("app.workspace")}</div>
  <nav aria-label={t("app.workspace")}>
    <a
      class={active === "overview" ? "active" : ""}
      href="#overview"
      aria-current={active === "overview" ? "location" : undefined}
    >
      <Icon name="grid" size={17} /><span>{t("app.overview")}</span>
    </a>
    <a
      class={active === "history" ? "active" : ""}
      href="#history"
      aria-current={active === "history" ? "location" : undefined}
    >
      <Icon name="chart" size={17} /><span>{t("app.history")}</span>
    </a>
    <a
      class={active === "servers" ? "active" : ""}
      href="#servers"
      aria-current={active === "servers" ? "location" : undefined}
    >
      <Icon name="server" size={17} /><span>{t("app.servers")}</span><b>
        {hostCount || "—"}
      </b>
    </a>
    <a
      class={active === "processes" ? "active" : ""}
      href="#processes"
      aria-current={active === "processes" ? "location" : undefined}
    >
      <Icon name="users" size={17} /><span>{t("app.processes")}</span>
    </a>
  </nav>
  <div class="new-sidebar-foot">
    <i class={connected ? "" : "offline"}></i><span>
      {connected
        ? demo
          ? t("app.demo")
          : t("app.connected")
        : t("app.disconnected")}
    </span><small>v1.0</small>
  </div>
</aside>
