<script lang="ts">
  import { onMount } from "svelte";
  import { api, auth, AuthError, consumeUrlToken } from "./lib/api.ts";
  import { language, t } from "./lib/i18n.ts";
  import {
    parseAppearance,
    paletteColors,
    type Palette,
    type Theme,
  } from "../appearance-preferences.ts";
  import type {
    History,
    HistoryMetric,
    Host,
    TimeRange,
    Overview,
  } from "../types.ts";
  import {
    historyParams,
    pinnedHosts as selectPinnedHosts,
    validRange,
  } from "./lib/selectors.ts";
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
  let historyError = $state("");
  let historyMetric = $state<HistoryMetric>("compute");
  let historyHours = $state(1);
  let historyHost = $state("");
  let customRange = $state<TimeRange | null>(null);
  let historyCycle = $state<number | null>(null);
  let active = $state("overview");
  let connected = $state(false);
  let refreshing = $state(false);
  let connectionError = $state("");
  let autoRefresh = $state(true);
  let clockOffset = $state(0);
  let selectedHost = $state<Host | null>(null);
  let selectedGpu = $state<number | undefined>(undefined);
  let pinned = $state<string[]>([]);
  let toast = $state("");
  let initialHashRestored = false;
  let appearance = $state(
    parseAppearance(localStorage.getItem("hqlab-monitor-appearance"), {
      theme: "system",
      palette: "green",
    }),
  );
  const root =
    typeof document === "undefined" ? null : document.documentElement;
  const data = (key: string, fallback: string) =>
    root?.dataset[key] || fallback;
  const brand = {
    mark: data("brandMark", "C"),
    name: data("brandName", "ClusterLens"),
    subtitle: data("brandSubtitle", "SERVER MONITORING"),
    workspace: data("workspace", "Workspace"),
    workspaceSubtitle: data("workspaceSubtitle", "Infrastructure"),
    avatar: data("avatar", "CL"),
  };
  let pinnedHosts = $derived(selectPinnedHosts(overview, pinned));

  function showToast(message: string) {
    toast = message;
    window.setTimeout(() => {
      if (toast === message) toast = "";
    }, 3200);
  }
  function applyAppearance() {
    if (!root) return;
    const dark =
      appearance.theme === "dark" ||
      (appearance.theme === "system" &&
        matchMedia("(prefers-color-scheme: dark)").matches);
    root.dataset.theme = dark ? "dark" : "light";
    root.dataset.palette = appearance.palette;
    const colors = paletteColors[appearance.palette];
    document
      .querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')
      .forEach((meta, index) => {
        meta.content = colors[index === 1 ? 1 : 0];
        meta.media = index === Number(dark) ? "all" : "not all";
      });
    try {
      localStorage.setItem(
        "hqlab-monitor-appearance",
        JSON.stringify(appearance),
      );
    } catch {
      /* memory fallback */
    }
  }
  function loadPinned() {
    try {
      pinned = JSON.parse(
        localStorage.getItem("hqlab-monitor-pinned-hosts") || "[]",
      ).filter((value: unknown): value is string => typeof value === "string");
    } catch {
      pinned = [];
    }
  }
  function togglePin(name: string) {
    if (!overview?.hosts.some((host) => host.name === name)) return;
    pinned = pinned.includes(name)
      ? pinned.filter((item) => item !== name)
      : [...pinned, name];
    try {
      localStorage.setItem(
        "hqlab-monitor-pinned-hosts",
        JSON.stringify(pinned),
      );
    } catch {
      showToast(t("app.storageWarning"));
    }
    showToast(
      pinned.includes(name)
        ? t("servers.pinnedToast", { name })
        : t("servers.unpinnedToast", { name }),
    );
  }
  async function loadHistory() {
    if (!overview || !token) return;
    const request = ++historyRequest;
    historyLoading = true;
    historyError = "";
    try {
      const params = historyParams(
        customRange,
        historyHours,
        historyHost,
        Date.now() / 1000 + clockOffset,
      );
      const next = await api.history(params);
      if (request !== historyRequest) return;
      history = next;
    } catch (error) {
      if (request !== historyRequest || error instanceof AuthError) return;
      history = null;
      historyError = `${t("history.loadFailed")} ${error instanceof Error ? error.message : String(error)}`;
    } finally {
      if (request === historyRequest) historyLoading = false;
    }
  }
  let historyRequest = 0;
  async function refresh(forceHistory = false) {
    if (!token || refreshing) return;
    refreshing = true;
    try {
      const next = await api.overview();
      overview = next;
      if (selectedHost)
        selectedHost =
          next.hosts.find((host) => host.name === selectedHost?.name) || null;
      connected = true;
      connectionError = "";
      clockOffset = next.server_time - Date.now() / 1000;
      if (forceHistory || !history || historyCycle !== next.last_cycle) {
        historyCycle = next.last_cycle;
        await loadHistory();
      }
    } catch (error) {
      if (error instanceof AuthError) {
        auth.clear(false);
        token = "";
        overview = null;
        history = null;
        connected = false;
        authError = t("app.invalidToken");
        return;
      }
      connected = false;
      connectionError = `${t("overview.connectionError")} ${error instanceof Error ? error.message : String(error)}`;
    } finally {
      refreshing = false;
    }
  }
  async function login(value: string) {
    if (!value.trim()) return;
    authBusy = true;
    authError = "";
    const snapshot = auth.beginLogin(value.trim());
    try {
      const next = await api.overview();
      auth.completeLogin(snapshot);
      token = auth.token;
      overview = next;
      connected = true;
      clockOffset = next.server_time - Date.now() / 1000;
      historyCycle = next.last_cycle;
      await loadHistory();
    } catch (error) {
      auth.clear(false);
      token = "";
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
    connected = false;
    selectedHost = null;
  }
  function openNode(host: Host, gpu?: number) {
    selectedHost = host;
    selectedGpu = gpu;
  }
  function chooseServers() {
    document
      .getElementById("servers")
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function changeTheme(value: Theme) {
    appearance = { ...appearance, theme: value };
    applyAppearance();
  }
  function changePalette(value: Palette) {
    appearance = { ...appearance, palette: value };
    applyAppearance();
  }
  function handleHistoryRange(range: {
    hours?: number;
    custom?: TimeRange | null;
    host?: string;
  }) {
    if (
      range.custom &&
      !validRange(range.custom, Date.now() / 1000 + clockOffset)
    ) {
      showToast(t("history.invalidRange"));
      return;
    }
    if (range.host !== undefined) historyHost = range.host;
    if (range.hours !== undefined) historyHours = range.hours;
    if (range.custom !== undefined) customRange = range.custom;
    void loadHistory();
  }
  async function exportHistory() {
    if (!history) return;
    try {
      const params = historyParams(
        customRange,
        historyHours,
        historyHost,
        Date.now() / 1000 + clockOffset,
      );
      if (historyMetric === "storage") params.set("metrics", "storage");
      const blob = await api.exportCsv(params);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download =
        historyMetric === "storage"
          ? "cluster-lens-storage.csv"
          : "cluster-lens-usage.csv";
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      showToast(t("history.exported"));
    } catch (error) {
      if (!(error instanceof AuthError))
        showToast(
          t("history.exportFailed", {
            error: error instanceof Error ? error.message : String(error),
          }),
        );
    }
  }
  $effect(() => {
    if (root) root.lang = $language;
  });
  onMount(() => {
    loadPinned();
    applyAppearance();
    const urlToken = consumeUrlToken();
    ready = true;
    if (urlToken) void login(urlToken);
    else if (token) void refresh(true);
    const onStorage = (event: StorageEvent) => {
      if (event.key === "hqlab-monitor-pinned-hosts" || event.key === null)
        loadPinned();
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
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
    if (!initialHashRestored) {
      initialHashRestored = true;
      const hash = location.hash.slice(1);
      if (hash)
        requestAnimationFrame(() =>
          document.getElementById(hash)?.scrollIntoView({ block: "start" }),
        );
    }
    return () => observer.disconnect();
  });
  $effect(() => {
    if (!ready || !token || !overview) return;
    const timer = window.setInterval(
      () => {
        if (autoRefresh && !document.hidden) void refresh();
      },
      Math.max(5, overview.interval) * 1000,
    );
    return () => window.clearInterval(timer);
  });
</script>

{#if !ready}<div class="new-loading">
    <span class="new-spinner"></span>{t("app.loading")}
  </div>{:else if !token}<AuthDialog
    {brand}
    error={authError}
    busy={authBusy}
    onSubmit={login}
  />{:else if !overview}<div class="new-loading">
    <span class="new-spinner"></span>{t("app.loading")}
  </div>{:else}<div class="new-app-shell">
    <Sidebar
      {brand}
      {active}
      hostCount={overview.hosts.length}
      {connected}
      demo={overview.demo}
    />
    <div class="new-main">
      <Topbar
        avatar={brand.avatar}
        theme={appearance.theme}
        palette={appearance.palette}
        onTheme={changeTheme}
        onPalette={changePalette}
        onLogout={logout}
      />
      <main>
        <OverviewSection
          {overview}
          {pinnedHosts}
          {connected}
          {refreshing}
          {autoRefresh}
          {clockOffset}
          {connectionError}
          onRefresh={() => refresh(true)}
          onAutoRefresh={(value) => (autoRefresh = value)}
          onOpenNode={openNode}
          onPin={togglePin}
          onChooseServers={chooseServers}
        /><HistoryPanel
          {history}
          hosts={overview.hosts}
          metric={historyMetric}
          selectedRange={historyHours}
          {historyHost}
          {customRange}
          loading={historyLoading}
          error={historyError}
          onMetric={(value) => (historyMetric = value)}
          onRange={handleHistoryRange}
          onExport={exportHistory}
          onOpenHost={(name) => {
            const host = overview?.hosts.find((item) => item.name === name);
            if (host) openNode(host);
          }}
        /><NodeGrid
          hosts={overview.hosts}
          {pinned}
          onOpen={openNode}
          onPin={togglePin}
        /><ProcessPanel
          {overview}
          onOpenHost={(name) => {
            const host = overview?.hosts.find((item) => item.name === name);
            if (host) openNode(host);
          }}
        />
        <footer class="new-page-footer">
          <span><b>{brand.mark}</b> {data("footer", brand.name)}</span><span>
            {t("app.localTime")} · {Intl.DateTimeFormat().resolvedOptions()
              .timeZone}
          </span>
        </footer>
      </main>
    </div>
  </div>
  {#if selectedHost}<NodeInspector
      host={selectedHost}
      initialGpu={selectedGpu}
      pinned={pinned.includes(selectedHost.name)}
      onPin={togglePin}
      onClose={() => (selectedHost = null)}
    />{/if}{#if toast}<div class="new-toast" role="status">
      {toast}
    </div>{/if}{/if}
