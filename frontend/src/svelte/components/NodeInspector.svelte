<script lang="ts">
  import type { Host } from "../../types.ts";
  import { t } from "../lib/i18n.ts";
  import {
    ago,
    bytes,
    dateTime,
    gpuMemory,
    gpuProviderLabel,
    num,
    pct,
    rate,
    shortTime,
    temperature,
    uptime,
  } from "../lib/format.ts";
  import { available, processCoverage } from "../lib/selectors.ts";
  import Icon from "./Icon.svelte";
  interface Props {
    host: Host;
    initialGpu?: number;
    pinned?: boolean;
    onClose: () => void;
    onPin?: (name: string) => void;
  }
  let { host, initialGpu, pinned = false, onClose, onPin }: Props = $props();
  let gpuFilter = $state("");
  $effect(() => {
    gpuFilter = initialGpu == null ? "" : String(initialGpu);
  });
  let online = $derived(available(host));
  let system = $derived(host.system || {});
  let selectedGpus = $derived(
    host.gpus.filter((gpu) => !gpuFilter || String(gpu.index) === gpuFilter),
  );
  let coverage = $derived(processCoverage(selectedGpus, [host]));
  let processes = $derived(
    selectedGpus
      .filter((gpu) => gpu.processes_available !== false)
      .flatMap((gpu) =>
        gpu.processes.map((process) => ({
          ...process,
          gpu: gpu.index,
          capacity: gpu.memory_total_mb,
        })),
      ),
  );
  const jump = (id: string) =>
    document
      .getElementById(id)
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
</script>

<svelte:window
  onkeydown={(event) => {
    if (event.key === "Escape") onClose();
  }}
/>
<div
  class="new-inspector-backdrop"
  role="presentation"
  onclick={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}
>
  <div
    class="new-inspector"
    role="dialog"
    aria-modal="true"
    aria-labelledby="inspector-title"
  >
    <header class="new-inspector-header">
      <div>
        <p class="new-eyebrow">{t("detail.title")}</p>
        <div class="new-inspector-title">
          <h2 id="inspector-title">{host.name}</h2>
          <span class={`new-status ${host.status}`}>
            <i></i>{host.status === "online"
              ? t("servers.healthy")
              : host.status === "warning"
                ? t("servers.warning")
                : host.status === "offline"
                  ? t("servers.offline")
                  : t("servers.pending")}
          </span>
        </div>
        <small class="mono">{host.address}</small><small>
          · {host.groups.join(" / ")}
        </small>
      </div>
      <div class="new-inspector-actions">
        <button
          class={`new-pin new-pin-labeled${pinned ? " active" : ""}`}
          onclick={() => onPin?.(host.name)}
        >
          <Icon name="pin" size={15} />{pinned
            ? t("servers.pinned")
            : t("servers.pin")}
        </button><button
          class="new-icon-button"
          aria-label={t("detail.close")}
          onclick={onClose}
        >
          <Icon name="close" size={17} />
        </button>
      </div>
    </header>
    <div class="new-inspector-body">
      {#if host.warnings?.length}<div class="new-detail-warnings">
          {#each host.warnings as warning}<p>
              <Icon name="alert" size={14} />{warning}
            </p>{/each}
        </div>{/if}
      {#if !online}<div class="new-detail-offline">
          <Icon
            name={host.status === "pending" ? "clock" : "server"}
            size={22}
          />
          <div>
            <h3>
              {host.status === "pending"
                ? t("servers.waitingReport")
                : t("servers.nodeOffline")}
            </h3>
            <p>{host.error || t("servers.noCurrentData")}</p>
            <small>
              {t("servers.lastSeen", { time: ago(host.last_seen) })}
            </small>
          </div>
        </div>{:else}
        <nav class="new-detail-jumps" aria-label={t("detail.jumpLabel")}>
          <button onclick={() => jump("detail-system")}>
            {t("detail.system")}
          </button><button onclick={() => jump("detail-gpus")}>
            {t("detail.gpuStatus")}
          </button><button onclick={() => jump("detail-processes")}>
            {t("detail.gpuProcesses")}
          </button><button onclick={() => jump("detail-storage")}>
            {t("detail.storage")}
          </button>
        </nav>
        <section id="detail-system">
          <h3><Icon name="server" size={15} />{t("detail.system")}</h3>
          <div class="new-detail-metric-grid">
            <div>
              <span>{t("detail.cpu")}</span><strong>
                {pct(system.cpu_percent, 1)}
              </strong><small>
                {num(system.cpu_count)}
                {t("detail.logicalCores")}
              </small>
            </div>
            <div>
              <span>{t("detail.memory")}</span><strong>
                {pct(system.memory_percent, 1)}
              </strong><small>
                {bytes(system.memory_used_bytes)} / {bytes(
                  system.memory_total_bytes,
                )}
              </small>
            </div>
            <div>
              <span>{t("detail.uptime")}</span><strong>
                {uptime(system.uptime_seconds)}
              </strong><small>{t("detail.running")}</small>
            </div>
            <div>
              <span>{t("detail.network")}</span><strong>
                {rate(system.network_rx_bytes_s)}
              </strong><small>
                {t("detail.sent")}
                {rate(system.network_tx_bytes_s)}
              </small>
            </div>
            <div>
              <span>{t("detail.diskThroughput")}</span><strong>
                {rate(system.disk_read_bytes_s)}
              </strong><small>
                {t("detail.write")}
                {rate(system.disk_write_bytes_s)}
              </small>
            </div>
            <div>
              <span>{t("detail.swap")}</span><strong>
                {pct(system.swap_percent, 1)}
              </strong><small>
                {bytes(system.swap_used_bytes)} / {bytes(
                  system.swap_total_bytes,
                )}
              </small>
            </div>
          </div>
          <dl class="new-detail-list">
            <div>
              <dt>{t("detail.os")}</dt>
              <dd>{system.os || "—"}</dd>
            </div>
            <div>
              <dt>{t("detail.kernel")}</dt>
              <dd>{system.kernel || "—"}</dd>
            </div>
            <div>
              <dt>{t("detail.load")}</dt>
              <dd>
                {(system.load || [])
                  .map((value) => num(value, 2))
                  .join(" / ") || "—"}
              </dd>
            </div>
            <div>
              <dt>{t("detail.collection")}</dt>
              <dd>{num(host.collection_ms)} ms</dd>
            </div>
            <div>
              <dt>{t("detail.lastUpdate")}</dt>
              <dd>{shortTime(host.checked_at)}</dd>
            </div>
            <div>
              <dt>{t("detail.source")}</dt>
              <dd>{gpuProviderLabel(host.gpu_provider)}</dd>
            </div>
          </dl>
        </section>
        <section id="detail-gpus">
          <h3>
            <Icon name="chip" size={15} />{t("detail.gpuStatus")}
            <small>{host.gpus.length}</small>
          </h3>
          {#if !host.gpus.length}<p class="new-subtle">
              {t("detail.noGpu")}
            </p>{:else}<div class="new-inspector-gpus">
              {#each host.gpus as gpu (gpu.index)}<article
                  class={gpuFilter === String(gpu.index) ? "focus-gpu" : ""}
                >
                  <header>
                    <div>
                      <strong>GPU {gpu.index}</strong><span>{gpu.name}</span>
                    </div>
                    <b>{pct(gpu.utilization, 1)}</b>
                  </header>
                  <div class="new-gpu-detail-meter">
                    <i
                      style={`width:${Math.min(100, Math.max(0, Number(gpu.utilization) || 0))}%`}
                    ></i>
                  </div>
                  <div class="new-detail-metric-grid compact">
                    <div>
                      <span>{t("detail.memory")}</span><strong>
                        {pct(gpu.memory_percent, 1)}
                      </strong><small>
                        {gpuMemory(gpu.memory_used_mb)} / {gpuMemory(
                          gpu.memory_total_mb,
                        )}
                      </small>
                    </div>
                    <div>
                      <span>{t("detail.temperature")}</span><strong>
                        {temperature(gpu.temperature)}
                      </strong><small>
                        {t("detail.power")}
                        {num(gpu.power_w, 1)} W
                      </small>
                    </div>
                    <div>
                      <span>{t("detail.fan")}</span><strong>
                        {pct(gpu.fan_percent, 1)}
                      </strong><small>
                        {t("detail.driver")}
                        {gpu.driver || "—"}
                      </small>
                    </div>
                    <div>
                      <span>{t("detail.powerLimit")}</span><strong>
                        {num(gpu.power_limit_w, 1)} W
                      </strong><small>
                        {t("detail.uuid")}
                        {gpu.uuid || "—"}
                      </small>
                    </div>
                  </div>
                  {#if gpu.nvml || gpu.dcgm}<div class="new-advanced-title">
                      {t("detail.advancedMetrics")}
                    </div>
                    <dl class="new-detail-list new-detail-list-compact">
                      {#if gpu.nvml}<div>
                          <dt>{t("detail.memoryActivity")}</dt>
                          <dd>{pct(gpu.nvml.memory_utilization_percent, 1)}</dd>
                        </div>
                        <div>
                          <dt>{t("detail.smClock")}</dt>
                          <dd>{num(gpu.nvml.sm_clock_mhz)} MHz</dd>
                        </div>
                        <div>
                          <dt>{t("detail.memoryClock")}</dt>
                          <dd>{num(gpu.nvml.memory_clock_mhz)} MHz</dd>
                        </div>
                        <div>
                          <dt>{t("detail.performanceState")}</dt>
                          <dd>
                            {gpu.nvml.performance_state == null
                              ? "—"
                              : `P${num(gpu.nvml.performance_state)}`}
                          </dd>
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
                          <dt>{t("detail.pcieLink")}</dt>
                          <dd>
                            Gen {num(gpu.nvml.pcie_link_gen)} · x{num(
                              gpu.nvml.pcie_link_width,
                            )}
                          </dd>
                        </div>
                        <div>
                          <dt>{t("detail.ecc")}</dt>
                          <dd>
                            {num(gpu.nvml.ecc_sbe_volatile)} / {num(
                              gpu.nvml.ecc_dbe_volatile,
                            )}
                          </dd>
                        </div>{/if}{#if gpu.dcgm}<div>
                          <dt>{t("detail.smActive")}</dt>
                          <dd>{pct(gpu.dcgm.sm_active_percent, 1)}</dd>
                        </div>
                        <div>
                          <dt>{t("detail.smClock")}</dt>
                          <dd>{num(gpu.dcgm.sm_clock_mhz)} MHz</dd>
                        </div>
                        <div>
                          <dt>{t("detail.memoryClock")}</dt>
                          <dd>{num(gpu.dcgm.memory_clock_mhz)} MHz</dd>
                        </div>
                        <div>
                          <dt>{t("detail.occupancy")}</dt>
                          <dd>{pct(gpu.dcgm.sm_occupancy_percent, 1)}</dd>
                        </div>
                        <div>
                          <dt>{t("detail.dramActive")}</dt>
                          <dd>{pct(gpu.dcgm.dram_active_percent, 1)}</dd>
                        </div>
                        <div>
                          <dt>{t("detail.pcieTraffic")}</dt>
                          <dd>
                            {rate(gpu.dcgm.pcie_rx_bytes_s)} / {rate(
                              gpu.dcgm.pcie_tx_bytes_s,
                            )}
                          </dd>
                        </div>
                        <div>
                          <dt>{t("detail.nvlinkTraffic")}</dt>
                          <dd>
                            {rate(gpu.dcgm.nvlink_rx_bytes_s)} / {rate(
                              gpu.dcgm.nvlink_tx_bytes_s,
                            )}
                          </dd>
                        </div>
                        <div>
                          <dt>{t("detail.tensorActive")}</dt>
                          <dd>{pct(gpu.dcgm.tensor_active_percent, 1)}</dd>
                        </div>
                        <div>
                          <dt>{t("detail.memoryTemperature")}</dt>
                          <dd>{temperature(gpu.dcgm.memory_temperature)}</dd>
                        </div>
                        <div>
                          <dt>{t("detail.errorCounts")}</dt>
                          <dd>
                            {num(gpu.dcgm.ecc_sbe_volatile)} / {num(
                              gpu.dcgm.ecc_dbe_volatile,
                            )}
                          </dd>
                        </div>
                        <div>
                          <dt>{t("detail.xid")}</dt>
                          <dd>{gpu.dcgm.xid_last ?? "—"}</dd>
                        </div>{/if}
                    </dl>{/if}<small class="new-gpu-process-summary">
                    {t("detail.memoryUsed")}
                    {gpuMemory(gpu.memory_used_mb)} / {gpuMemory(
                      gpu.memory_total_mb,
                    )} · {t("detail.processCount", {
                      count: gpu.processes.length,
                    })}{gpu.processes_available === false
                      ? ` · ${t("detail.processInfoUnavailable")}`
                      : ""}
                  </small>
                </article>{/each}
            </div>{/if}
        </section>
        <section id="detail-processes">
          <div class="new-detail-section-heading">
            <h3><Icon name="users" size={15} />{t("detail.gpuProcesses")}</h3>
            <label>
              {t("detail.filterGpu")}<select bind:value={gpuFilter}>
                <option value="">
                  {t("detail.allGpu")}
                </option>{#each host.gpus as gpu}<option value={gpu.index}>
                    GPU {gpu.index}
                  </option>{/each}
              </select>
            </label>
          </div>
          {#if coverage.unavailable && processes.length}<p
              class="new-coverage-note"
            >
              <Icon name="info" size={13} />{t("detail.partialProcesses")}
            </p>{/if}
          <div class="new-table-wrap">
            <table class="new-table">
              <thead>
                <tr>
                  <th>{t("detail.user")}</th><th>GPU</th><th>
                    {t("detail.pid")}
                  </th><th>{t("detail.process")}</th><th>
                    {t("detail.type")}
                  </th><th>{t("detail.memoryUsed")}</th>
                </tr>
              </thead><tbody>
                {#if processes.length}{#each processes as process}<tr>
                      <td>{process.user || t("processes.unknownUser")}</td><td>
                        GPU {process.gpu}
                      </td><td class="mono">{process.pid}</td><td
                        title={process.name}
                      >
                        {process.name.split("/").filter(Boolean).pop() ||
                          process.name}
                      </td><td>{process.type || "—"}</td><td>
                        {gpuMemory(process.memory_mb)}
                      </td>
                    </tr>{/each}{:else}<tr>
                    <td colspan="6" class="new-table-empty">
                      {coverage.unavailable
                        ? t("detail.processesUnavailable")
                        : t("detail.noProcesses")}
                    </td>
                  </tr>{/if}
              </tbody>
            </table>
          </div>
        </section>
        <section id="detail-storage">
          <h3><Icon name="server" size={15} />{t("detail.storage")}</h3>
          {#if system.disks?.length}<div class="new-table-wrap">
              <table class="new-table">
                <thead>
                  <tr>
                    <th>{t("detail.mount")}</th><th>{t("detail.type")}</th><th>
                      {t("detail.usage")}
                    </th><th>{t("detail.mountUsage")}</th><th>
                      {t("detail.available")}
                    </th><th>
                      {t("detail.inodeUsage")}
                    </th>
                  </tr>
                </thead><tbody>
                  {#each system.disks as disk}<tr>
                      <td>{disk.mount}</td><td>{disk.fs_type || "—"}</td><td>
                        <span
                          class={(disk.percent || 0) >= 85 ? "warning" : ""}
                        >
                          {pct(disk.percent, 1)}
                        </span>
                      </td><td>
                        {bytes(disk.used_bytes)} / {bytes(disk.total_bytes)}
                      </td><td>{bytes(disk.available_bytes)}</td><td>
                        {pct(disk.inode_percent, 1)} · {num(disk.inodes_free)} / {num(
                          disk.inodes_total,
                        )}
                      </td>
                    </tr>{/each}
                </tbody>
              </table>
            </div>{:else}<p class="new-subtle">{t("detail.noStorage")}</p>{/if}
          <h4>{t("detail.blockDevices")}</h4>
          {#if system.block_devices?.length}<div class="new-table-wrap">
              <table class="new-table">
                <thead>
                  <tr>
                    <th>{t("detail.device")}</th><th>{t("detail.read")}</th><th>
                      {t("detail.write")}
                    </th><th>{t("detail.iops")}</th><th>
                      {t("detail.latency")}
                    </th><th>{t("detail.busy")}</th><th>
                      {t("detail.inFlight")}
                    </th>
                  </tr>
                </thead><tbody>
                  {#each system.block_devices as device}<tr>
                      <td>{device.name}</td><td>
                        {rate(device.read_bytes_s)}
                      </td><td>{rate(device.write_bytes_s)}</td><td>
                        {num(device.read_iops, 1)} / {num(device.write_iops, 1)}
                      </td><td>
                        {num(device.read_latency_ms, 2)} / {num(
                          device.write_latency_ms,
                          2,
                        )} ms
                      </td><td>{pct(device.busy_percent, 1)}</td><td>
                        {num(device.in_flight, 1)}
                      </td>
                    </tr>{/each}
                </tbody>
              </table>
            </div>{:else}<p class="new-subtle">
              {t("detail.noBlockDevices")}
            </p>{/if}
          <h4>{t("detail.smart")}</h4>
          {#if system.smart?.length}<div class="new-smart-grid">
              {#each system.smart as smart}<article class="new-smart-card">
                  <header>
                    <div>
                      <strong>{smart.device}</strong><small>
                        {smart.protocol || t("detail.smart")}
                        · {smart.source || "—"} · {smart.model || "—"}
                      </small>
                    </div>
                    <span
                      class={smart.passed === true
                        ? "good"
                        : smart.passed === false
                          ? "warning"
                          : ""}
                    >
                      {smart.passed === true
                        ? t("detail.smartStatusOk")
                        : smart.read_status === "partial"
                          ? t("detail.smartStatusPartial")
                          : smart.read_status === "standby"
                            ? t("detail.smartStatusStandby")
                            : smart.read_status === "unavailable"
                              ? t("detail.smartStatusUnavailable")
                              : t("detail.smartStatusUnknown")}
                    </span>
                  </header>
                  <dl class="new-smart-metrics">
                    <div>
                      <dt>{t("detail.temperature")}</dt>
                      <dd>{temperature(smart.temperature_c)}</dd>
                    </div>
                    <div>
                      <dt>{t("detail.wear")}</dt>
                      <dd>{pct(smart.percentage_used, 1)}</dd>
                    </div>
                    <div>
                      <dt>{t("detail.spare")}</dt>
                      <dd>{pct(smart.available_spare_percent, 1)}</dd>
                    </div>
                    <div>
                      <dt>{t("detail.powerOn")}</dt>
                      <dd>{num(smart.power_on_hours)}</dd>
                    </div>
                    <div>
                      <dt>{t("detail.cycles")}</dt>
                      <dd>{num(smart.power_cycles)}</dd>
                    </div>
                    <div>
                      <dt>{t("detail.mediaErrors")}</dt>
                      <dd>{num(smart.media_errors)}</dd>
                    </div>
                    <div>
                      <dt>{t("detail.errorLog")}</dt>
                      <dd>{num(smart.error_log_entries)}</dd>
                    </div>
                    <div>
                      <dt>{t("detail.unsafeShutdowns")}</dt>
                      <dd>{num(smart.unsafe_shutdowns)}</dd>
                    </div>
                    <div>
                      <dt>{t("detail.observed")}</dt>
                      <dd title={dateTime(smart.observed_at)}>
                        {ago(smart.observed_at)}
                      </dd>
                    </div>
                  </dl>
                </article>{/each}
            </div>{:else}<p class="new-subtle">{t("detail.noSmart")}</p>{/if}
        </section>
      {/if}
    </div>
  </div>
</div>
