import { $, createToast } from "./dom.ts";
import { createAuth } from "./auth.ts";
import { createApi } from "./api.ts";
import { createState } from "./state.ts";
import { readPinnedHosts, PIN_STORAGE_KEY } from "./preferences.ts";
import { createConnections, loadFrontend } from "./connections.ts";
import { dateInput } from "./format.ts";
import { createNodesView } from "./nodes.ts";
import { createProcessesView } from "./processes.ts";
import { createDetailView } from "./detail.ts";
import { createHistoryView } from "./history.ts";
import { createOverviewView } from "./overview.ts";
import { createWorkspaceNavigation } from "./navigation.ts";
import { createController } from "./controller.ts";
import { requireAuth, bindAuthControls } from "./auth-controls.ts";
import { bindWorkspaceControls } from "./workspace-controls.ts";
import { bindHistoryControls } from "./history-controls.ts";

// Composition root only; there are no exported globals or test-only hooks.
async function bootstrap() {
  const connections = createConnections(
    await loadFrontend((...args) => window.fetch(...args)),
    location.origin,
    () => localStorage,
    () => sessionStorage,
  );
  const local = connections.storage(() => localStorage);
  const session = connections.storage(() => sessionStorage);
  const state = createState(readPinnedHosts(local));
  const toast = createToast();
  const auth = createAuth({
    local,
    session,
    onSharedChange: () => location.reload(),
  });
  const api = createApi({
    auth,
    fetch: (...args) => window.fetch(...args),
    onUnauthorized: requireAuth,
    baseUrl: connections.backend === location.origin ? "" : connections.backend,
  });
  const nodes = createNodesView(state, toast, local);
  const processes = createProcessesView(state);
  const detail = createDetailView(state, nodes.pinButton);
  const history = createHistoryView(state);
  const overview = createOverviewView(state, () => auth.token, {
    ...nodes,
    ...processes,
    ...detail,
  });
  const navigation = createWorkspaceNavigation();
  const controller = createController(state, auth, api, {
    ...overview,
    ...history,
    ...navigation,
  });
  bindAuthControls(auth, api, controller, toast, connections);
  bindWorkspaceControls(
    state,
    nodes,
    detail,
    processes.renderProcesses,
    local,
    connections.key(PIN_STORAGE_KEY),
  );
  bindHistoryControls(
    state,
    api,
    controller.loadHistory,
    history.renderHistory,
    toast,
  );

  $("#refresh-button").addEventListener(
    "click",
    () => void controller.refreshOverview(true),
  );
  $("#auto-refresh").addEventListener("change", () => {
    overview.updateFreshness();
    if ($<HTMLInputElement>("#auto-refresh").checked)
      void controller.refreshOverview(true);
  });
  window.addEventListener("appearance-storage-error", () =>
    toast("浏览器无法保存配色设置，仅本标签页生效"),
  );
  let resizeTimer: ReturnType<typeof setTimeout>;
  new ResizeObserver(() => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(history.renderChart, 120);
  }).observe($("#chart-container"));
  $("#local-date").textContent = new Date().toLocaleDateString("zh-CN", {
    year: "numeric",
    month: "long",
    day: "numeric",
    weekday: "short",
  });
  $("#timezone-label").textContent =
    `时间均为本地时区 · ${Intl.DateTimeFormat().resolvedOptions().timeZone}`;
  $<HTMLInputElement>("#range-start").value = dateInput(
    new Date(Date.now() - 6 * 3600000),
  );
  $<HTMLInputElement>("#range-end").value = dateInput(new Date());
  const canRefresh = () =>
    $<HTMLInputElement>("#auto-refresh").checked &&
    !document.hidden &&
    !$<HTMLDialogElement>("#auth-dialog").open;
  setInterval(overview.updateFreshness, 1000);
  setInterval(() => {
    if (canRefresh()) void controller.refreshOverview();
  }, 5000);
  document.addEventListener("visibilitychange", () => {
    if (canRefresh()) void controller.refreshOverview(true);
  });
  void controller.refreshOverview(true);
}
void bootstrap().catch(() => {
  $("#connection-error").textContent =
    "前端连接配置加载失败，请检查 clusterlens-config.json、网络和 HTTPS 设置后刷新页面。未向后端发送访问令牌。";
  $("#connection-error").hidden = false;
});
