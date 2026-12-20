<script lang="ts">
  import type { Host } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import {
    ago,
    bytes,
    dateTime,
    gpuMemory,
    pct,
    temperature,
    num,
  } from "../lib/format.ts";
  interface Props {
    host: Host;
    onClose: () => void;
  }
  let { host, onClose }: Props = $props();
</script>

<div
  class="new-inspector-backdrop"
  role="presentation"
  onclick={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}
  onkeydown={(event) => {
    if (event.key === "Escape") onClose();
  }}
>
  <aside class="new-inspector">
    <header>
      <div>
        <p class="new-eyebrow">{t("detail.title")}</p>
        <h2>{host.name}</h2>
        <small>{host.address} · {host.groups.join(" / ")}</small>
      </div>
      <button
        class="new-icon-button"
        aria-label={t("detail.close")}
        onclick={onClose}
      >
        ×
      </button>
    </header>
    <div class="new-inspector-body">
      <section>
        <h3>{t("detail.system")}</h3>
        <div class="new-facts">
          <div>
            <span>{t("detail.cpu")}</span><strong>
              {pct(host.system?.cpu_percent, 1)}
            </strong>
          </div>
          <div>
            <span>{t("detail.memory")}</span><strong>
              {pct(host.system?.memory_percent, 1)}
            </strong>
          </div>
          <div>
            <span>{t("detail.uptime")}</span><strong>
              {host.system?.uptime_seconds
                ? `${Math.floor(host.system.uptime_seconds / 86400)}d`
                : "—"}
            </strong>
          </div>
        </div>
        <dl class="new-detail-list">
          <div>
            <dt>{t("detail.os")}</dt>
            <dd>{host.system?.os || "—"}</dd>
          </div>
          <div>
            <dt>{t("detail.kernel")}</dt>
            <dd>{host.system?.kernel || "—"}</dd>
          </div>
          <div>
            <dt>{t("detail.driver")}</dt>
            <dd>{host.gpus[0]?.driver || "—"}</dd>
          </div>
          <div>
            <dt>{t("detail.source")}</dt>
            <dd>{host.gpu_provider || "NVIDIA-SMI"}</dd>
          </div>
        </dl>
      </section>
      <section>
        <h3>{t("detail.gpuStatus")} <small>{host.gpus.length}</small></h3>
        {#if !host.gpus.length}<p>{t("detail.noGpu")}</p>{:else}<div
            class="new-inspector-gpus"
          >
            {#each host.gpus as gpu}<article>
                <header>
                  <strong>GPU {gpu.index} · {gpu.name}</strong><span>
                    {pct(gpu.utilization, 1)}
                  </span>
                </header>
                <div class="new-facts">
                  <div>
                    <span>{t("detail.memory")}</span><strong>
                      {pct(gpu.memory_percent, 1)}
                    </strong>
                  </div>
                  <div>
                    <span>{t("detail.temperature")}</span><strong>
                      {temperature(gpu.temperature)}
                    </strong>
                  </div>
                  <div>
                    <span>{t("detail.power")}</span><strong>
                      {num(gpu.power_w)} W
                    </strong>
                  </div>
                </div>
                <small>
                  {t("detail.memoryUsed")}
                  {gpuMemory(gpu.memory_used_mb)} / {gpuMemory(
                    gpu.memory_total_mb,
                  )} · {t("detail.processCount", {
                    count: gpu.processes.length,
                  })}
                </small>
                {#if gpu.nvml || gpu.dcgm}<div
                    class="new-detail-list new-detail-list-compact"
                  >
                    {#if gpu.nvml}<div>
                        <dt>{t("detail.smClock")}</dt>
                        <dd>{num(gpu.nvml.sm_clock_mhz)} MHz</dd>
                      </div>
                      <div>
                        <dt>{t("detail.memoryClock")}</dt>
                        <dd>{num(gpu.nvml.memory_clock_mhz)} MHz</dd>
                      </div>
                      <div>
                        <dt>{t("detail.performanceState")}</dt>
                        <dd>{gpu.nvml.performance_state ?? "—"}</dd>
                      </div>
                      <div>
                        <dt>{t("detail.pcieTraffic")}</dt>
                        <dd>
                          {num(gpu.nvml.pcie_rx_kb_s)} / {num(
                            gpu.nvml.pcie_tx_kb_s,
                          )} KB/s
                        </dd>
                      </div>
                      <div>
                        <dt>{t("detail.ecc")}</dt>
                        <dd>
                          {num(gpu.nvml.ecc_sbe_volatile)} / {num(
                            gpu.nvml.ecc_dbe_volatile,
                          )}
                        </dd>
                      </div>{/if}
                    {#if gpu.dcgm}<div>
                        <dt>SM active</dt>
                        <dd>{pct(gpu.dcgm.sm_active_percent, 1)}</dd>
                      </div>
                      <div>
                        <dt>SM occupancy</dt>
                        <dd>{pct(gpu.dcgm.sm_occupancy_percent, 1)}</dd>
                      </div>
                      <div>
                        <dt>DRAM active</dt>
                        <dd>{pct(gpu.dcgm.dram_active_percent, 1)}</dd>
                      </div>
                      <div>
                        <dt>Tensor active</dt>
                        <dd>{pct(gpu.dcgm.tensor_active_percent, 1)}</dd>
                      </div>{/if}
                  </div>{/if}
                {#if gpu.processes.length}<details class="new-process-details">
                    <summary>
                      {t("detail.processes")} · {gpu.processes.length}
                    </summary>
                    <div class="new-table-wrap">
                      <table class="new-table">
                        <thead>
                          <tr>
                            <th>{t("detail.pid")}</th><th>
                              {t("detail.user")}
                            </th><th>{t("detail.process")}</th><th>
                              {t("detail.memoryUsed")}
                            </th>
                          </tr>
                        </thead><tbody>
                          {#each gpu.processes as process}<tr>
                              <td>{process.pid}</td><td>
                                {process.user || "—"}
                              </td><td>{process.name}</td><td>
                                {gpuMemory(process.memory_mb)}
                              </td>
                            </tr>{/each}
                        </tbody>
                      </table>
                    </div>
                  </details>{/if}
              </article>{/each}
          </div>{/if}
      </section>
      <section>
        <h3>{t("detail.storage")}</h3>
        {#if !host.system?.disks?.length}<p>
            {t("detail.noStorage")}
          </p>{:else}<div class="new-table-wrap">
            <table class="new-table">
              <thead>
                <tr>
                  <th>{t("detail.mount")}</th><th>{t("detail.type")}</th><th>
                    {t("detail.usage")}
                  </th><th>{t("detail.available")}</th>
                </tr>
              </thead><tbody>
                {#each host.system.disks as disk}<tr>
                    <td>{disk.mount}</td><td>{disk.fs_type || "—"}</td><td>
                      {pct(disk.percent, 1)}
                    </td><td>{bytes(disk.available_bytes)}</td>
                  </tr>{/each}
              </tbody>
            </table>
          </div>{/if}
        {#if host.system?.block_devices?.length}<h4>
            {t("detail.blockDevices")}
          </h4>
          <div class="new-table-wrap">
            <table class="new-table">
              <thead>
                <tr>
                  <th>{t("detail.device")}</th><th>{t("detail.read")}</th><th>
                    {t("detail.write")}
                  </th><th>{t("detail.iops")}</th><th>{t("detail.busy")}</th>
                </tr>
              </thead><tbody>
                {#each host.system.block_devices as device}<tr>
                    <td>{device.name}</td><td>
                      {num(device.read_bytes_s)} B/s
                    </td><td>{num(device.write_bytes_s)} B/s</td><td>
                      {num(device.read_iops)} / {num(device.write_iops)}
                    </td><td>{pct(device.busy_percent, 1)}</td>
                  </tr>{/each}
              </tbody>
            </table>
          </div>{:else}<p class="new-subtle">
            {t("detail.noBlockDevices")}
          </p>{/if}
        {#if host.system?.smart?.length}<h4>{t("detail.smart")}</h4>
          <div class="new-table-wrap">
            <table class="new-table">
              <thead>
                <tr>
                  <th>{t("detail.device")}</th><th>{t("detail.health")}</th><th>
                    {t("detail.model")}
                  </th><th>{t("detail.temperature")}</th><th>
                    {t("detail.wear")}
                  </th><th>{t("detail.observed")}</th>
                </tr>
              </thead><tbody>
                {#each host.system.smart as smart}<tr>
                    <td>{smart.device}</td><td>
                      {smart.passed === true ? "PASSED" : smart.read_status}
                    </td><td>{smart.model || "—"}</td><td>
                      {temperature(smart.temperature_c)}
                    </td><td>{pct(smart.percentage_used, 1)}</td><td
                      title={dateTime(smart.observed_at)}
                    >
                      {ago(smart.observed_at)}
                    </td>
                  </tr>{/each}
              </tbody>
            </table>
          </div>{:else}<p class="new-subtle">{t("detail.noSmart")}</p>{/if}
      </section>
    </div>
  </aside>
</div>
