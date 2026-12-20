<script lang="ts">
  import { language, setLanguage, t } from "../lib/i18n.ts";
  import type { Palette, Theme } from "../../appearance-preferences.ts";
  import Icon from "./Icon.svelte";
  interface Props {
    theme?: Theme;
    palette?: Palette;
    avatar?: string;
    onTheme: (value: Theme) => void;
    onPalette: (value: Palette) => void;
    onLogout: () => void;
  }
  let {
    theme = "system",
    palette = "green",
    avatar = "CL",
    onTheme,
    onPalette,
    onLogout,
  }: Props = $props();
  let open = $state(false);
  const paletteNames: Palette[] = [
    "green",
    "blue",
    "purple",
    "amber",
    "teal",
    "rose",
    "slate",
    "stone",
  ];
  function changeLanguage(value: string) {
    if (value !== "en" && value !== "zh-CN") return;
    setLanguage(value);
    location.reload();
  }
</script>

<header class="new-topbar">
  <div class="new-breadcrumb">
    <span>{t("app.workspace")}</span><Icon name="chevron" size={13} /><strong>
      {t("app.monitoring")}
    </strong>
  </div>
  <div class="new-top-actions">
    <span class="new-date">
      {new Date().toLocaleDateString($language === "en" ? "en-US" : "zh-CN", {
        year: "numeric",
        month: "short",
        day: "numeric",
        weekday: "short",
      })}
    </span>
    <div class="new-appearance">
      <button
        class="new-icon-button"
        aria-label={t("app.appearance")}
        aria-expanded={open}
        onclick={() => (open = !open)}
      >
        <Icon name="palette" size={17} />
      </button>{#if open}<div
          class="new-appearance-panel"
          role="dialog"
          aria-label={t("app.appearance")}
        >
          <strong>{t("app.preferences")}</strong>
          <label>
            {t("app.theme")}<select
              value={theme}
              onchange={(event) =>
                onTheme(
                  (event.currentTarget as HTMLSelectElement).value as Theme,
                )}
            >
              <option value="system">{t("app.system")}</option><option
                value="light"
              >
                {t("app.light")}
              </option><option value="dark">{t("app.dark")}</option>
            </select>
          </label>
          <label>
            {t("app.palette")}<select
              value={palette}
              onchange={(event) =>
                onPalette(
                  (event.currentTarget as HTMLSelectElement).value as Palette,
                )}
            >
              {#each paletteNames as value}<option {value}>
                  {t(`palette.${value}`)}
                </option>{/each}
            </select>
          </label>
          <label>
            {t("app.language")}<select
              value={$language}
              onchange={(event) =>
                changeLanguage(
                  (event.currentTarget as HTMLSelectElement).value,
                )}
            >
              <option value="zh-CN">{t("app.chinese")}</option><option
                value="en"
              >
                {t("app.english")}
              </option>
            </select>
          </label>
          <p>{t("app.paletteHint")}</p>
        </div>{/if}
    </div>
    <button
      class="new-icon-button"
      aria-label={t("app.logout")}
      title={t("app.logoutHint")}
      onclick={onLogout}
    >
      <Icon name="logout" size={17} />
    </button>
    <span class="new-avatar">{avatar}</span>
  </div>
</header>
