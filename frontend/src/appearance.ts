import {
  APPEARANCE_KEY,
  isPalette,
  isTheme,
  paletteColors,
  parseAppearance,
} from "./appearance-preferences.ts";
import { escapeHTML } from "./format.ts";

// Boot-only script. Svelte owns the controls after mount, while this script
// keeps the selected theme and palette ahead of the first stylesheet paint.
const root = document.documentElement;
const defaults = {
  theme: isTheme(root.dataset.defaultTheme)
    ? root.dataset.defaultTheme
    : "system",
  palette: isPalette(root.dataset.defaultPalette)
    ? root.dataset.defaultPalette
    : "green",
};
function read() {
  try {
    return parseAppearance(localStorage.getItem(APPEARANCE_KEY), defaults);
  } catch {
    return defaults;
  }
}
function apply() {
  const preference = read();
  const dark =
    preference.theme === "dark" ||
    (preference.theme === "system" &&
      matchMedia("(prefers-color-scheme: dark)").matches);
  root.dataset.theme = dark ? "dark" : "light";
  root.dataset.palette = preference.palette;
  const colors = paletteColors[preference.palette];
  document
    .querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')
    .forEach((meta, index) => {
      meta.content = colors[index === 1 ? 1 : 0];
      meta.media = index === Number(dark) ? "all" : "not all";
    });
  const icon = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
  if (icon && icon.dataset.custom !== "/brand-icon.png") {
    const mark = escapeHTML(root.dataset.brandMark || "C");
    const color = dark ? colors[1] : colors[0];
    icon.href = `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="17" fill="${color}"/><text x="32" y="44" text-anchor="middle" font-family="sans-serif" font-weight="700" font-size="40" fill="#fff">${mark}</text></svg>`)}`;
  }
}
apply();
matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", apply);
window.addEventListener("storage", (event) => {
  if (event.key === APPEARANCE_KEY) apply();
});
