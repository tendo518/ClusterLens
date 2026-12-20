import { writable, get } from "svelte/store";
import zh from "../../locales/zh-CN.json";
import en from "../../locales/en.json";

export type Language = "zh-CN" | "en";
export const LANGUAGE_KEY = "hqlab-monitor-language";
const catalogs: Record<Language, Record<string, string>> = { "zh-CN": zh, en };
export const language = writable<Language>(readLanguage());

function readLanguage(): Language {
  try {
    return localStorage.getItem(LANGUAGE_KEY) === "en" ? "en" : "zh-CN";
  } catch {
    return "zh-CN";
  }
}

export function setLanguage(next: Language) {
  language.set(next);
  try {
    localStorage.setItem(LANGUAGE_KEY, next);
  } catch {
    /* memory fallback */
  }
}

export function t(key: string, values: Record<string, string | number> = {}) {
  const template =
    catalogs[get(language)][key] || catalogs["zh-CN"][key] || key;
  return template.replace(/\{(\w+)\}/g, (_, name: string) =>
    String(values[name] ?? `{${name}}`),
  );
}
