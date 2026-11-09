import { AuthError } from "./auth.ts";
import type { Auth } from "./auth.ts";
import type { Overview, History } from "./types.ts";

export interface ApiOptions {
  auth: Auth;
  fetch: typeof fetch;
  onUnauthorized: () => void;
  timeout?: () => AbortSignal;
  baseUrl?: string;
}
export function createApi({
  auth,
  fetch: fetcher,
  onUnauthorized,
  timeout = () => AbortSignal.timeout(20000),
  baseUrl = "",
}: ApiOptions) {
  const lifetime = new AbortController();
  let disposed = false;
  function check(snapshot: ReturnType<Auth["snapshot"]>) {
    if (disposed) throw new AuthError("连接已切换");
    auth.check(snapshot);
  }
  async function request(
    path: string,
    snapshot = auth.snapshot(),
  ): Promise<Response> {
    check(snapshot);
    let response: Response;
    try {
      response = await fetcher(baseUrl + path, {
        headers: snapshot.token
          ? { Authorization: `Bearer ${snapshot.token}` }
          : {},
        signal: AbortSignal.any([timeout(), lifetime.signal]),
        cache: "no-store",
        credentials: "omit",
        redirect: "error",
      });
    } catch (error) {
      check(snapshot);
      throw error;
    }
    check(snapshot);
    if (response.status === 401) {
      auth.clear(!!snapshot.token);
      onUnauthorized();
      throw new AuthError("需要访问令牌");
    }
    if (!response.ok) {
      let message = `请求失败 (${response.status})`;
      try {
        const body: unknown = await response.json();
        if (
          body &&
          typeof body === "object" &&
          "error" in body &&
          typeof body.error === "string"
        )
          message = body.error || message;
      } catch {
        /* Non-JSON gateway errors. */
      }
      check(snapshot);
      throw new Error(message);
    }
    return response;
  }
  async function json<T>(path: string): Promise<T> {
    const snapshot = auth.snapshot();
    try {
      const data: T = await (await request(path, snapshot)).json();
      check(snapshot); // The body may resolve after another login or logout.
      return data;
    } catch (error) {
      check(snapshot);
      throw error;
    }
  }
  async function exportCsv(params: URLSearchParams): Promise<Blob> {
    const snapshot = auth.snapshot();
    try {
      const blob = await (
        await request(`/api/export.csv?${params}`, snapshot)
      ).blob();
      check(snapshot);
      return blob;
    } catch (error) {
      check(snapshot);
      throw error;
    }
  }
  return {
    dispose() {
      disposed = true;
      lifetime.abort();
    },
    async validate() {
      const runtime = await json<{ application?: string; version?: string }>(
        "/api/runtime",
      );
      if (
        runtime.application !== "hqlab-monitor" ||
        typeof runtime.version !== "string"
      )
        throw new Error("目标不是兼容的 ClusterLens 后端");
      const data = await json<Overview>("/api/overview");
      if (
        !Array.isArray(data.hosts) ||
        !Number.isFinite(data.server_time) ||
        !Number.isFinite(data.interval)
      )
        throw new Error("后端返回的监控数据不兼容");
    },
    overview: () => json<Overview>("/api/overview"),
    history: (params: URLSearchParams) =>
      json<History>(`/api/history?${params}`),
    exportCsv,
  };
}
export type Api = ReturnType<typeof createApi>;
