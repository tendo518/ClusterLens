<script lang="ts">
  import { t } from "../lib/i18n.ts";
  import Icon from "./Icon.svelte";
  interface Props {
    error?: string;
    busy?: boolean;
    onSubmit: (token: string) => void;
    brand?: { mark: string; name: string };
  }
  let {
    error = "",
    busy = false,
    onSubmit,
    brand = { mark: "C", name: "ClusterLens" },
  }: Props = $props();
  let token = $state("");
</script>

<div class="new-auth-backdrop">
  <form
    class="new-auth-card"
    onsubmit={(event) => {
      event.preventDefault();
      onSubmit(token);
    }}
  >
    <span class="new-brand-mark">{brand.mark}</span>
    <p class="new-auth-kicker">{brand.name}</p>
    <h1>{t("app.signIn")}</h1>
    <p>{t("app.viewerTokenHint")}</p>
    <label>
      {t("app.viewerToken")}<input
        id="access-token"
        type="password"
        bind:value={token}
        autocomplete="off"
        required
      />
    </label>
    {#if error}<p class="new-error" role="alert">
        <Icon name="alert" size={14} />{error}
      </p>{/if}
    <button class="new-primary" disabled={busy}>
      {busy ? t("app.signingIn") : t("app.signInAction")}
      <Icon name="arrow" size={15} />
    </button>
    <small>{t("app.signInHint")}</small>
  </form>
</div>
