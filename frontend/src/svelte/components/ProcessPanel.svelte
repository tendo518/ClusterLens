<script lang="ts">
  import type { Overview } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import { gpuMemory, initials, num } from "../lib/format.ts";
  import { processCoverage, processPage } from "../lib/selectors.ts";
  import Icon from "./Icon.svelte";
  interface Props {
    overview?: Overview | null;
    onOpenHost?: (name: string) => void;
  }
  let { overview = null, onOpenHost = () => {} }: Props = $props();
  let search = $state("");
  let user = $state("");
  let page = $state(1);
  let pageSize = $state(25);
  let result = $derived(processPage(overview, user, search, page, pageSize));
  let coverage = $derived(
    processCoverage(
      (overview?.hosts || [])
        .filter((host) => ["online", "warning"].includes(host.status))
        .flatMap((host) => host.gpus),
      (overview?.hosts || []).filter((host) =>
        ["online", "warning"].includes(host.status),
      ),
    ),
  );
  let unreadable = $derived(
    coverage.unavailable > 0 && result.all.length === 0,
  );
  let selectedUsers = $derived(
    [...result.users.entries()].sort((a, b) => b[1] - a[1]).slice(0, 12),
  );
  $effect(() => {
    if (page > result.last) page = result.last;
  });
</script>

<section id="processes" class="new-section new-panel new-process-panel">
  <div class="new-panel-heading">
    <div>
      <p class="new-eyebrow">
        <Icon name="users" size={12} />
        {t("app.processes")}
      </p>
      <h2>
        {t("processes.title")}
        <small>{unreadable ? "—" : result.all.length}</small>
      </h2>
    </div>
    <label class="new-search-field new-process-search">
      <Icon name="search" size={15} /><input
        placeholder={t("processes.search")}
        aria-label={t("processes.search")}
        bind:value={search}
        oninput={() => (page = 1)}
      />
    </label>
  </div>
  <div class="new-user-strip">
    <button
      class={`new-user-pill${!user ? " active" : ""}`}
      onclick={() => {
        user = "";
        page = 1;
      }}
    >
      <Icon name="users" size={13} />{t("processes.allUsers")}
      <b>{unreadable ? "—" : result.users.size}</b>
    </button>{#each selectedUsers as [name, memory] (name)}<button
        class={`new-user-pill${user === name ? " active" : ""}`}
        onclick={() => {
          user = name;
          page = 1;
        }}
      >
        <i>{initials(name)}</i>{name}<b>{num(memory / 1024, 1)}G</b>
      </button>{/each}{#if result.users.size > 12}<span class="new-user-more">
        {t("processes.moreUsers")}
      </span>{/if}
  </div>
  {#if coverage.unavailable}<div class="new-coverage-note">
      <Icon name="info" size={13} />{unreadable
        ? t("processes.coverageUnavailable")
        : t("processes.coveragePartial")}
    </div>{/if}
  <div class="new-table-wrap">
    <table class="new-table new-process-table">
      <thead>
        <tr>
          <th>{t("detail.user")}</th><th>{t("processes.serverGpu")}</th><th>
            {t("detail.pid")}
          </th><th>{t("processes.process")}</th><th>{t("detail.type")}</th><th>
            {t("processes.gpuMemory")}
          </th>
        </tr>
      </thead><tbody>
        {#if result.visible.length}{#each result.visible as row (row.host + row.pid + row.gpu)}<tr>
              <td>
                <span class="new-user-cell">
                  <i>{initials(row.user)}</i>{row.user ||
                    t("processes.unknownUser")}
                </span>
              </td><td>
                <button
                  class="new-table-link"
                  onclick={() => onOpenHost(row.host)}
                >
                  {row.host}
                </button><span class="new-muted"> / GPU {row.gpu}</span>
              </td><td class="mono">{row.pid}</td><td
                class="new-process-name"
                title={row.name}
              >
                {row.name.split("/").filter(Boolean).pop() || row.name}
              </td><td>
                <span class="new-type-tag">{row.type || "—"}</span>
              </td><td>
                <div class="new-memory-cell">
                  <span>{gpuMemory(row.memory_mb)}</span><i>
                    <em
                      style={`width:${Math.min(100, Math.max(0, row.capacity ? (Number(row.memory_mb) / row.capacity) * 100 : 0))}%`}
                    ></em>
                  </i>
                </div>
              </td>
            </tr>{/each}{:else}<tr>
            <td colspan="6" class="new-table-empty">
              {result.all.length
                ? t("processes.noMatch")
                : unreadable
                  ? t("processes.coverageUnavailable")
                  : t("processes.noData")}
            </td>
          </tr>{/if}
      </tbody>
    </table>
  </div>
  <footer class="new-pagination">
    <span>
      {unreadable
        ? t("processes.coverageUnavailable")
        : `${result.rows.length ? `${result.start + 1}–${result.end} / ` : ""}${result.rows.length} ${t("processes.rows")}`}
    </span><label>
      {t("processes.perPage")}<select
        value={pageSize}
        onchange={(event) => {
          pageSize = Number((event.currentTarget as HTMLSelectElement).value);
          page = 1;
        }}
      >
        <option value="25">25</option><option value="50">50</option><option
          value="100"
        >
          100
        </option>
      </select>
    </label>
    <div class="new-page-buttons">
      <button
        disabled={page <= 1}
        aria-label={t("processes.first")}
        onclick={() => (page = 1)}
      >
        «
      </button><button disabled={page <= 1} onclick={() => page--}>
        {t("processes.previous")}
      </button><span>{result.pages ? page : 0} / {result.pages}</span><button
        disabled={page >= result.last}
        onclick={() => page++}
      >
        {t("processes.next")}
      </button><button
        disabled={page >= result.last}
        aria-label={t("processes.last")}
        onclick={() => (page = result.last)}
      >
        »
      </button>
    </div>
  </footer>
</section>
