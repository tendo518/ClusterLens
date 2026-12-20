<script lang="ts">
  import { t } from "../lib/i18n.ts";
  interface Props {
    error?: string;
    busy?: boolean;
    onSubmit: (token: string) => void;
  }
  let { error = "", busy = false, onSubmit }: Props = $props();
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
    <span class="new-brand-mark">C</span>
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
    {#if error}<p class="new-error">{error}</p>{/if}
    <button class="new-primary" disabled={busy}>
      {t("app.signInAction")} →
    </button>
  </form>
</div>
