<script lang="ts">
  import type { Host, ProcessRow } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import { gpuMemory } from "../lib/format.ts";
  interface Props {
    hosts?: Host[];
  }
  let { hosts = [] }: Props = $props();
  let search = $state("");
  let page = $state(1);
  const pageSize = 25;
  let all = $derived(
    hosts
      .filter((host) => ["online", "warning"].includes(host.status))
      .flatMap((host) =>
        host.gpus.flatMap((gpu) =>
          gpu.processes.map(
            (process) =>
              ({ ...process, host: host.name, gpu: gpu.index }) as ProcessRow,
          ),
        ),
      ),
  );
  let rows = $derived(
    all.filter((row) =>
      `${row.user || "unknown"} ${row.host} ${row.pid} ${row.name} GPU${row.gpu}`
        .toLowerCase()
        .includes(search.toLowerCase()),
    ),
  );
  let pages = $derived(Math.max(1, Math.ceil(rows.length / pageSize)));
  let visible = $derived(rows.slice((page - 1) * pageSize, page * pageSize));
  $effect(() => {
    if (page > pages) page = pages;
  });
</script>

<section id="processes" class="new-section new-panel">
  <div class="new-panel-heading">
    <div>
      <p class="new-eyebrow">{t("app.processes")}</p>
      <h2>{t("processes.title")} <small>{all.length}</small></h2>
    </div>
    <input
      class="new-search"
      placeholder={t("processes.search")}
      bind:value={search}
      oninput={() => (page = 1)}
    />
  </div>
  {#if !visible.length}<div class="new-empty">
      <p>{rows.length ? t("processes.noMatch") : t("processes.noData")}</p>
    </div>{:else}<div class="new-table-wrap">
      <table class="new-table">
        <thead>
          <tr>
            <th>{t("detail.type")}</th><th>{t("processes.serverGpu")}</th><th>
              PID
            </th><th>{t("processes.process")}</th><th>
              {t("processes.gpuMemory")}
            </th>
          </tr>
        </thead><tbody>
          {#each visible as row}<tr>
              <td>{row.user || "—"}</td><td>{row.host} / GPU {row.gpu}</td><td>
                {row.pid}
              </td><td>{row.name}</td><td>{gpuMemory(row.memory_mb)}</td>
            </tr>{/each}
        </tbody>
      </table>
    </div>
    <footer class="new-pagination">
      <span>
        {t("processes.pageOf", { count: rows.length, page, pages })}
      </span><button disabled={page <= 1} onclick={() => page--}>
        {t("processes.previous")}
      </button><button disabled={page >= pages} onclick={() => page++}>
        {t("processes.next")}
      </button>
    </footer>{/if}
</section>
