<script lang="ts">
  import { onMount } from "svelte";
  import { api, auth, AuthError, consumeUrlToken } from "./lib/api.ts";
  import { language, t } from "./lib/i18n.ts";
  import {
    paletteColors,
    parseAppearance,
    type Palette,
    type Theme,
  } from "../appearance-preferences.ts";
  import type { History, HistoryMetric, Overview, Host } from "../types.ts";
  import Sidebar from "./components/Sidebar.svelte";
  import Topbar from "./components/Topbar.svelte";
  import AuthDialog from "./components/AuthDialog.svelte";
  import OverviewSection from "./components/OverviewSection.svelte";
  import HistoryPanel from "./components/HistoryPanel.svelte";
  import NodeGrid from "./components/NodeGrid.svelte";
  import ProcessPanel from "./components/ProcessPanel.svelte";
  import NodeInspector from "./components/NodeInspector.svelte";

  let ready = $state(false);
  let token = $state(auth.token);
  let authError = $state("");
  let authBusy = $state(false);
  let overview = $state<Overview | null>(null);
  let history = $state<History | null>(null);
  let historyLoading = $state(false);
  let metric = $state<HistoryMetric>("compute");
  let historyHours = $state(1);
  let active = $state("overview");
  let connected = $state(true);
  let autoRefresh = $state(true);
  let selectedHost = $state<Host | null>(null);
  let pinned = $state<string[]>([]);
  let appearance = $state(
    parseAppearance(localStorage.getItem("hqlab-monitor-appearance"), {
      theme: "system",
      palette: "green",
    }),
  );

  async function loadHistory(hours = historyHours) {
    if (!overview) return;
    historyLoading = true;
    try {
      const end = Math.floor(Date.now() / 1000);
      history = await api.history(
        new URLSearchParams({
          start: String(end - hours * 3600),
          end: String(end),
        }),
      );
    } finally {
      historyLoading = false;
    }
  }
  async function refresh() {
    if (!token) return;
    try {
      overview = await api.overview();
      connected = true;
      await loadHistory();
    } catch (error) {
      if (error instanceof AuthError) return;
      connected = false;
    }
  }
  async function login(value: string) {
    if (!value.trim()) return;
    authBusy = true;
    authError = "";
    const snapshot = auth.beginLogin(value.trim());
    try {
      await api.overview();
      auth.completeLogin(snapshot);
      token = auth.token;
      await refresh();
    } catch (error) {
      authError =
        error instanceof AuthError ? t("app.invalidToken") : String(error);
    } finally {
      authBusy = false;
    }
  }
  function logout() {
    auth.clear();
    token = "";
    overview = null;
    history = null;
  }
  function changeTheme(value: Theme) {
    appearance = { ...appearance, theme: value };
    saveAppearance();
  }
  function changePalette(value: Palette) {
    appearance = { ...appearance, palette: value };
    saveAppearance();
  }
  function saveAppearance() {
    const dark =
      appearance.theme === "dark" ||
      (appearance.theme === "system" &&
        matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.documentElement.dataset.palette = appearance.palette;
    const colors = paletteColors[appearance.palette];
    document
      .querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')
      .forEach((meta, index) => {
        meta.content = colors[index === 1 ? 1 : 0];
        meta.media = index === Number(dark) ? "all" : "not all";
      });
    localStorage.setItem(
      "hqlab-monitor-appearance",
      JSON.stringify(appearance),
    );
  }
  function togglePin(name: string) {
    pinned = pinned.includes(name)
      ? pinned.filter((item) => item !== name)
      : [...pinned, name];
    localStorage.setItem("hqlab-monitor-pinned-hosts", JSON.stringify(pinned));
  }
  function openNode(host: Host) {
    selectedHost = host;
  }
  function exportHistory() {
    if (!history) return;
    const rows = [
      [
        "timestamp",
        "gpu",
        "cpu",
        "gpu_memory",
        "disk_read_bytes_s",
        "disk_write_bytes_s",
      ],
      ...history.points.map((point) => [
        point.ts,
        point.gpu ?? "",
        point.cpu ?? "",
        point.gpu_memory ?? "",
        point.disk_read_bytes_s ?? "",
        point.disk_write_bytes_s ?? "",
      ]),
    ].map((row) =>
      row.map((value) => `"${String(value).replaceAll('"', '""')}"`).join(","),
    );
    const blob = new Blob([rows.join("\n")], {
      type: "text/csv;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `cluster-lens-history-${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }
  $effect(() => {
    document.documentElement.lang = $language;
  });
  onMount(() => {
    try {
      pinned = JSON.parse(
        localStorage.getItem("hqlab-monitor-pinned-hosts") || "[]",
      ).filter((value: unknown): value is string => typeof value === "string");
    } catch {
      pinned = [];
    }
    const urlToken = consumeUrlToken();
    if (urlToken) void login(urlToken);
    else if (token) void refresh();
    ready = true;
    const timer = window.setInterval(() => {
      if (autoRefresh && token && !document.hidden) void refresh();
    }, 30000);
    return () => clearInterval(timer);
  });
  $effect(() => {
    if (!ready || !overview) return;
    const sections = ["overview", "history", "servers", "processes"]
      .map((id) => document.getElementById(id))
      .filter((section): section is HTMLElement => Boolean(section));
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
        if (visible?.target.id) active = visible.target.id;
      },
      { rootMargin: "-18% 0px -64% 0px", threshold: [0.05, 0.2, 0.5] },
    );
    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  });
</script>

{#if !ready}
  <div class="new-loading">{t("app.loading")}</div>
{:else if !token}
  <AuthDialog error={authError} busy={authBusy} onSubmit={login} />
{:else if !overview}
  <div class="new-loading">{t("app.loading")}</div>
{:else}
  <div class="new-app-shell">
    <Sidebar {active} hostCount={overview.hosts.length} {connected} />
    <div class="new-main">
      <Topbar
        theme={appearance.theme}
        palette={appearance.palette}
        onTheme={changeTheme}
        onPalette={changePalette}
        onLogout={logout}
      />
      <main>
        <OverviewSection
          {overview}
          {connected}
          {autoRefresh}
          onRefresh={refresh}
          onAutoRefresh={(value) => (autoRefresh = value)}
          onOpenNode={openNode}
        />
        <HistoryPanel
          {history}
          {metric}
          loading={historyLoading}
          onMetric={(value) => {
            metric = value;
          }}
          onRange={(hours) => {
            historyHours = hours;
            void loadHistory(hours);
          }}
          onExport={exportHistory}
        />
        <NodeGrid
          hosts={overview.hosts}
          {pinned}
          onOpen={openNode}
          onPin={togglePin}
        />
        <ProcessPanel hosts={overview.hosts} />
      </main>
    </div>
  </div>
  {#if selectedHost}<NodeInspector
      host={selectedHost}
      onClose={() => (selectedHost = null)}
    />{/if}
{/if}
