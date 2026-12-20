import type {
  AppState,
  GPU,
  Host,
  HostStatus,
  ProcessRow,
  TimeRange,
} from "../../types.ts";

export const available = (host: Host) =>
  host.status === "online" || host.status === "warning";

export function processCoverage(gpus: GPU[], hosts: Host[] = []) {
  const unavailable = gpus.filter(
    (gpu) => gpu.processes_available === false,
  ).length;
  const missingSource = hosts.some(
    (host) =>
      available(host) &&
      (host.gpu_provider === "dcgm" || host.gpu_provider === "nvml") &&
      !host.gpus.length,
  );
  return {
    readable: gpus.length - unavailable,
    unavailable: unavailable + Number(missingSource),
  };
}

export function allProcesses(overview: AppState["overview"]): ProcessRow[] {
  return (overview?.hosts || []).filter(available).flatMap((host) =>
    host.gpus.flatMap((gpu) =>
      (gpu.processes_available === false ? [] : gpu.processes).map(
        (process) => ({
          ...process,
          host: host.name,
          address: host.address,
          gpu: gpu.index,
          capacity: gpu.memory_total_mb,
        }),
      ),
    ),
  );
}

export function filteredHosts(
  overview: AppState["overview"],
  search: string,
  status: HostStatus | "all",
) {
  const query = search.trim().toLowerCase();
  return (overview?.hosts || []).filter(
    (host) =>
      (status === "all" || host.status === status) &&
      `${host.name} ${host.address} ${host.gpus.map((gpu) => gpu.name).join(" ")}`
        .toLowerCase()
        .includes(query),
  );
}

export function pinnedHosts(overview: AppState["overview"], pinned: string[]) {
  const managed = new Map(
    (overview?.hosts || []).map((host) => [host.name, host]),
  );
  return pinned
    .map((name) => managed.get(name))
    .filter((host): host is Host => Boolean(host));
}

export function processPage(
  overview: AppState["overview"],
  user: string,
  search: string,
  page: number,
  pageSize: number,
) {
  const all = allProcesses(overview);
  const users = new Map<string, number>();
  for (const process of all) {
    if (process.user)
      users.set(
        process.user,
        (users.get(process.user) || 0) + (process.memory_mb || 0),
      );
  }
  const query = search.trim().toLowerCase();
  const rows = all
    .filter(
      (process) =>
        (!user || process.user === user) &&
        `${process.user || "未知"} ${process.host} ${process.address} ${process.pid} ${process.name} GPU${process.gpu}`
          .toLowerCase()
          .includes(query),
    )
    .sort((a, b) => (b.memory_mb || 0) - (a.memory_mb || 0));
  const pages = Math.ceil(rows.length / pageSize);
  const last = Math.max(1, pages);
  const current = Math.min(last, Math.max(1, page));
  const start = (current - 1) * pageSize;
  const end = Math.min(start + pageSize, rows.length);
  return {
    all,
    users,
    rows,
    pages,
    last,
    page: current,
    start,
    end,
    visible: rows.slice(start, end),
  };
}

export function historyParams(
  custom: TimeRange | null,
  hours: number,
  historyHost: string,
  now: number,
): URLSearchParams {
  const end = custom?.end ?? now;
  const start = custom?.start ?? end - hours * 3600;
  return new URLSearchParams({
    start: String(Math.floor(start)),
    end: String(Math.floor(end)),
    ...(historyHost ? { host: historyHost } : {}),
  });
}

export function validRange(range: TimeRange, now: number) {
  return (
    Number.isFinite(range.start) &&
    Number.isFinite(range.end) &&
    range.start < range.end &&
    range.end - range.start <= 31 * 86400 &&
    range.end <= now + 60
  );
}

export function maxDisk(host: Host) {
  const disks = host.system?.disks || [];
  return disks.length ? Math.max(...disks.map((disk) => disk.percent)) : null;
}

export function processCount(host: Host) {
  return new Set(
    host.gpus.flatMap((gpu) =>
      gpu.processes_available === false
        ? []
        : gpu.processes.map((process) => process.pid),
    ),
  ).size;
}
