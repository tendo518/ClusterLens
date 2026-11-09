import type { StorageProvider, StorageAccess } from "./preferences.ts";

export interface FrontendConfig {
  version: 1;
  apiBaseUrl: string;
  allowBackendSwitch: boolean;
  allowedBackendUrls: string[];
}
export const DEFAULT_FRONTEND: FrontendConfig = {
  version: 1,
  apiBaseUrl: "",
  allowBackendSwitch: false,
  allowedBackendUrls: [],
};
const SELECTED = "clusterlens-selected-backend";
const SAVED = "clusterlens-backends";

export function normalizeBackend(value: string): string {
  if (
    !value ||
    value.length > 2048 ||
    /[^\x21-\x7e]|\\|\?|#|@|%/.test(value) ||
    !/^https?:\/\/[^/]+\/?$/i.test(value)
  )
    throw new Error("后端地址必须是无凭据、路径和参数的 HTTP(S) origin");
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    throw new Error("后端地址无效");
  }
  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    !url.hostname ||
    !/^(?:[a-z0-9.-]+|\[[0-9a-f:]+\])$/i.test(url.hostname) ||
    url.hostname.length > 253 ||
    url.port === "0"
  )
    throw new Error("后端地址必须是无凭据、路径和参数的 HTTP(S) origin");
  const rawHost = value
    .replace(/^https?:\/\//i, "")
    .replace(/\/$/, "")
    .split(":")[0]
    .toLowerCase();
  if (
    /^(?:[0-9]+|0x[0-9a-f]+)$/i.test(
      rawHost.replace(/\.$/, "").split(".").at(-1) || "",
    ) &&
    rawHost !== url.hostname
  )
    throw new Error("请使用完整、规范的 IPv4 地址");
  return url.origin;
}

export function parseFrontend(value: unknown): FrontendConfig {
  if (
    !value ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    Object.keys(value).some((key) => !Object.hasOwn(DEFAULT_FRONTEND, key))
  )
    throw new Error("前端公开配置无效；不得包含令牌或未知字段");
  const config = { ...DEFAULT_FRONTEND, ...value };
  if (
    config.version !== 1 ||
    typeof config.allowBackendSwitch !== "boolean" ||
    typeof config.apiBaseUrl !== "string" ||
    !Array.isArray(config.allowedBackendUrls) ||
    config.allowedBackendUrls.length > 32 ||
    config.allowedBackendUrls.some((item) => typeof item !== "string")
  )
    throw new Error("前端公开配置无效");
  config.apiBaseUrl = config.apiBaseUrl
    ? normalizeBackend(config.apiBaseUrl)
    : "";
  config.allowedBackendUrls = [
    ...new Set(config.allowedBackendUrls.map(normalizeBackend)),
  ];
  if (
    config.allowedBackendUrls.length &&
    !config.allowedBackendUrls.includes(config.apiBaseUrl)
  )
    throw new Error("默认后端必须在后端白名单中");
  return config;
}

export async function loadFrontend(
  fetcher: typeof fetch,
): Promise<FrontendConfig> {
  const response = await fetcher("/clusterlens-config.json", {
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
    signal: AbortSignal.timeout(10000),
  });
  // Old bundled centers lack this endpoint. All other failures are fail-closed:
  // a broken configured deployment must not accidentally send credentials locally.
  if (response.status === 404) {
    await response.body?.cancel();
    return { ...DEFAULT_FRONTEND, allowedBackendUrls: [] };
  }
  if (!response.ok || Number(response.headers.get("content-length")) > 16384) {
    await response.body?.cancel();
    throw new Error("无法读取前端公开配置");
  }
  const reader = response.body?.getReader();
  if (!reader) throw new Error("前端公开配置为空");
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let text = "",
    bytes = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > 16384) {
        await reader.cancel();
        throw new Error("前端公开配置过大");
      }
      text += decoder.decode(value, { stream: true });
    }
    text += decoder.decode();
  } finally {
    reader.releaseLock();
  }
  return parseFrontend(JSON.parse(text));
}

function read(storage: StorageProvider, key: string): string {
  try {
    return storage().getItem(key) || "";
  } catch {
    return "";
  }
}
export function memoryStorage(): StorageProvider {
  const data = new Map<string, string>();
  return () => ({
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => {
      data.set(key, value);
    },
    removeItem: (key) => {
      data.delete(key);
    },
  });
}

export function createConnections(
  config: FrontendConfig,
  pageOrigin: string,
  local: StorageProvider,
  session: StorageProvider,
) {
  const page = normalizeBackend(pageOrigin);
  function validate(value: string): string {
    const target = normalizeBackend(value);
    if (page.startsWith("https:") && target.startsWith("http:"))
      throw new Error("HTTPS 前端不能连接 HTTP 后端，请为后端配置 HTTPS");
    if (
      config.allowedBackendUrls.length &&
      !config.allowedBackendUrls.includes(target)
    )
      throw new Error("后端地址不在部署允许的白名单中");
    if (!config.allowBackendSwitch && target !== (config.apiBaseUrl || page))
      throw new Error("此部署使用固定后端，不允许切换");
    return target;
  }
  const fallback = validate(config.apiBaseUrl || page);
  let backend = fallback;
  if (config.allowBackendSwitch) {
    try {
      backend = validate(
        read(session, SELECTED) || read(local, SELECTED) || fallback,
      );
    } catch {
      /* Ignore obsolete saved selections, not invalid deployment config. */
    }
  }
  const key = (name: string, target = backend) =>
    target === page ? name : name + "@" + encodeURIComponent(target);
  function storage(
    provider: StorageProvider,
    target = backend,
  ): StorageProvider {
    return () => {
      const source = provider();
      const access: StorageAccess = {
        getItem: (name) => source.getItem(key(name, target)),
        setItem: (name, value) => source.setItem(key(name, target), value),
        removeItem: (name) => source.removeItem(key(name, target)),
      };
      return access;
    };
  }
  function saved(): string[] {
    let values: unknown;
    try {
      values = JSON.parse(read(local, SAVED) || "[]");
    } catch {
      values = [];
    }
    const result = new Set([backend]);
    const candidates = [
      ...config.allowedBackendUrls,
      ...(Array.isArray(values) ? values.slice(0, 32) : []),
    ];
    for (const value of candidates) {
      try {
        if (typeof value === "string") result.add(validate(value));
      } catch {
        /* Ignore disallowed or corrupt saved addresses. */
      }
    }
    return [...result];
  }
  function select(value: string) {
    const target = validate(value);
    for (const provider of [local, session]) {
      try {
        provider().setItem(SELECTED, target);
      } catch {
        /* Try the other storage. */
      }
    }
    if ((read(session, SELECTED) || read(local, SELECTED)) !== target)
      throw new Error("浏览器无法保存连接选择，请允许会话存储后重试");
    try {
      local().setItem(
        SAVED,
        JSON.stringify([...new Set([target, ...saved()])].slice(0, 32)),
      );
    } catch {
      /* The active connection can still use session storage. */
    }
  }
  return {
    backend,
    config,
    validate,
    key,
    storage,
    saved,
    select,
    local,
    session,
  };
}
export type Connections = ReturnType<typeof createConnections>;
