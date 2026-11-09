import { $, errorMessage } from "./dom.ts";
import {
  AuthError,
  AUTH_REVISION_KEY,
  TOKEN_STORAGE_KEY,
  createAuth,
} from "./auth.ts";
import type { Auth } from "./auth.ts";
import { createApi, type Api } from "./api.ts";
import type { Controller } from "./controller.ts";
import { memoryStorage, type Connections } from "./connections.ts";

export function requireAuth() {
  $("#logout-button").hidden = true;
  $("#cancel-auth").hidden = true;
  const detail = $<HTMLDialogElement>("#node-dialog"),
    dialog = $<HTMLDialogElement>("#auth-dialog");
  if (detail.open) detail.close();
  if (!dialog.open) dialog.showModal();
}
export function bindAuthControls(
  auth: Auth,
  api: Api,
  controller: Controller,
  toast: (message: string) => void,
  connections: Connections,
) {
  const dialog = $<HTMLDialogElement>("#auth-dialog");
  const form = $<HTMLFormElement>("#auth-form");
  const address = $<HTMLInputElement>("#backend-address");
  const token = $<HTMLInputElement>("#access-token");
  const saved = $<HTMLSelectElement>("#saved-backend");
  const switchButton = $<HTMLButtonElement>("#use-saved-connection");
  const submit = $<HTMLButtonElement>("#auth-form button[type=submit]");
  const cancel = $<HTMLButtonElement>("#cancel-auth");
  $("#active-backend").textContent = connections.backend;
  $("#backend-indicator").textContent = connections.backend;
  $("#backend-notice").hidden =
    connections.backend === location.origin &&
    !connections.config.allowBackendSwitch;
  $("#connections-button").title = "切换监控中心：" + connections.backend;
  address.value = connections.backend;
  $("#connection-fields").hidden = !connections.config.allowBackendSwitch;
  switchButton.hidden = !connections.config.allowBackendSwitch;
  $("#connections-button").hidden = !connections.config.allowBackendSwitch;
  for (const backend of connections.saved())
    saved.add(new Option(backend, backend));
  saved.addEventListener("change", () => {
    if (saved.value) address.value = saved.value;
    token.value = "";
    switchButton.disabled = !saved.value;
  });
  address.addEventListener("input", () => {
    // Editing the recipient must never carry the previous recipient's token.
    token.value = "";
    saved.value = "";
    switchButton.disabled = true;
  });
  $("#connections-button").addEventListener("click", () => {
    address.value = connections.backend;
    saved.value = "";
    switchButton.disabled = true;
    token.value = "";
    cancel.hidden = !auth.token;
    $("#auth-error").hidden = true;
    if (!dialog.open) dialog.showModal();
  });
  cancel.addEventListener("click", () => {
    if (auth.token) {
      token.value = "";
      dialog.close();
    }
  });
  dialog.addEventListener("close", () => {
    if (!dialog.open) token.value = "";
  });
  $("#logout-button").addEventListener("click", () => {
    api.dispose();
    auth.clear();
    location.reload();
  });
  window.addEventListener("storage", (event) => {
    try {
      if (
        event.storageArea !== localStorage ||
        ![
          connections.key(TOKEN_STORAGE_KEY),
          connections.key(AUTH_REVISION_KEY),
          null,
        ].includes(event.key)
      )
        return;
    } catch {
      return;
    }
    auth.sync();
  });
  dialog.addEventListener("cancel", (event) => {
    if (!auth.token || submit.disabled) event.preventDefault();
    else token.value = "";
  });
  function showError(error: unknown) {
    $("#auth-error").textContent =
      error instanceof AuthError
        ? "令牌无效或登录状态已变更，请重试。"
        : `无法连接服务：${errorMessage(error)}`;
    $("#auth-error").hidden = false;
  }
  switchButton.addEventListener("click", () => {
    try {
      if (!saved.value) return;
      connections.select(saved.value);
      api.dispose();
      location.reload(); // New document = new requests, state, history and pins.
    } catch (error) {
      showError(error);
    }
  });
  function storedAuth(backend: string) {
    return createAuth({
      local: connections.storage(connections.local, backend),
      session: connections.storage(connections.session, backend),
      onSharedChange: () => {},
    });
  }
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const controls = [submit, address, token, saved, switchButton, cancel];
    controls.forEach((control) => {
      control.disabled = true;
    });
    $("#auth-error").hidden = true;
    let candidate: Api | null = null;
    try {
      const backend = connections.validate(
        connections.config.allowBackendSwitch
          ? address.value.trim()
          : connections.backend,
      );
      const value = token.value.trim();
      const destination =
        backend === connections.backend ? auth : storedAuth(backend);
      const boundary = destination.snapshot();
      // Unvalidated credentials live only in memory. A 401 cannot erase an
      // existing valid login, including one saved for the candidate backend.
      const temporary = memoryStorage();
      const probe = createAuth({
        local: temporary,
        session: memoryStorage(),
        onSharedChange: () => {},
      });
      probe.beginLogin(value);
      candidate = createApi({
        auth: probe,
        fetch: (...args) => window.fetch(...args),
        baseUrl: backend === location.origin ? "" : backend,
        onUnauthorized: () => {},
      });
      if (backend === location.origin) await candidate.overview();
      else await candidate.validate();
      destination.check(boundary);
      if (backend !== connections.backend) connections.select(backend);
      const snapshot = destination.beginLogin(value);
      const persisted = destination.completeLogin(snapshot);
      if (!persisted && backend === connections.backend)
        toast(
          "浏览器无法持久保存令牌，当前会话仍可使用；重新打开可能需要再次登录。",
        );
      if (backend !== connections.backend) {
        // Reload only if this exact validated token can survive that reload.
        // This includes session-only fallback and excludes quota/stale-value loss.
        if (storedAuth(backend).token !== value) {
          connections.select(connections.backend);
          throw new Error(
            "浏览器无法保存新连接的令牌，未切换；请释放存储空间后重试",
          );
        }
        token.value = "";
        api.dispose();
        location.reload();
        return;
      }
      token.value = "";
      dialog.close();
      await controller.refreshOverview(true);
    } catch (error) {
      showError(error);
    } finally {
      candidate?.dispose();
      controls.forEach((control) => {
        control.disabled = false;
      });
      switchButton.disabled = !saved.value;
    }
  });
}
