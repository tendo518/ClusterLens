import { get } from "svelte/store";
import { language, t } from "./i18n.ts";

export const finite = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value);
const locale = () => (get(language) === "en" ? "en-US" : "zh-CN");
export function num(value: unknown, digits = 0) {
  return finite(value)
    ? value.toLocaleString(locale(), {
        maximumFractionDigits: digits,
        minimumFractionDigits: digits,
      })
    : "—";
}
export const pct = (value: unknown, digits = 0) =>
  finite(value) ? `${num(value, digits)}%` : "—";
export const bytes = (value: unknown, digits = 1) => {
  if (!finite(value)) return "—";
  let amount = value,
    index = 0;
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  while (amount >= 1024 && index < units.length - 1) {
    amount /= 1024;
    index++;
  }
  return `${num(amount, index ? digits : 0)} ${units[index]}`;
};
export const gpuMemory = (mb: unknown) =>
  bytes(finite(mb) ? mb * 1024 ** 2 : null);
export const rate = (value: unknown) =>
  finite(value) ? `${bytes(value)}/s` : "—";
export const temperature = (value: unknown) =>
  finite(value) ? `${num(value)} °C` : "—";
export const dateTime = (value: unknown) =>
  finite(value)
    ? new Date(value * 1000).toLocaleString(locale(), { hour12: false })
    : "—";
export function ago(value: unknown) {
  if (!finite(value)) return "—";
  const seconds = Math.max(0, Math.floor(Date.now() / 1000 - value));
  if (get(language) === "en") {
    if (seconds < 60) return `${seconds}s ago`;
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
    return `${Math.floor(seconds / 86400)}d ago`;
  }
  if (seconds < 60) return `${seconds} 秒前`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} 分钟前`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} 小时前`;
  return `${Math.floor(seconds / 86400)} 天前`;
}
export const statusLabel = (status: string) =>
  ({
    online: t("servers.healthy"),
    warning: t("servers.warning"),
    offline: t("servers.offline"),
    pending: t("servers.pending"),
  })[status] || status;

export const statusKey = (status: string) =>
  ({
    online: "online",
    warning: "warning",
    offline: "offline",
    pending: "pending",
  })[status] || status;

export const gpuProviderLabel = (provider?: string) =>
  provider === "dcgm" ? "DCGM" : provider === "nvml" ? "NVML" : "NVIDIA-SMI";

export const initials = (value: unknown) =>
  String(value || "?")
    .slice(0, 2)
    .toUpperCase();

export function uptime(seconds: unknown) {
  if (!finite(seconds)) return "—";
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return days ? `${days}d ${hours}h` : `${hours}h ${minutes}m`;
}

export function shortTime(value: unknown) {
  return finite(value)
    ? new Date(value * 1000).toLocaleTimeString(locale(), {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
      })
    : "—";
}

export function dateInput(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}

export function ratePair(read: unknown, write: unknown) {
  return `${rate(read)} / ${rate(write)}`;
}
