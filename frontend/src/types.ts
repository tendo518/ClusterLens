// Public JSON API contracts. Missing/unknown measurements remain null/undefined;
// renderers must never turn missing or offline metrics into a measured zero.
export type Measurement = number | null | undefined;
export type GPUProvider = "nvidia-smi" | "dcgm" | "nvml";
export type HostStatus = "online" | "warning" | "offline" | "pending";
export interface GPUProcess {
  pid: number;
  user: string | null;
  name: string;
  type?: string | null;
  memory_mb?: Measurement;
}
interface DeviceCounters {
  sm_clock_mhz?: Measurement;
  memory_clock_mhz?: Measurement;
  ecc_sbe_volatile?: Measurement;
  ecc_dbe_volatile?: Measurement;
}
export interface NVMLMetrics extends DeviceCounters {
  memory_utilization_percent?: Measurement;
  performance_state?: Measurement;
  pcie_tx_kb_s?: Measurement;
  pcie_rx_kb_s?: Measurement;
  pcie_link_gen?: Measurement;
  pcie_link_width?: Measurement;
}
export interface DCGMMetrics extends DeviceCounters {
  sm_active_percent?: Measurement;
  sm_occupancy_percent?: Measurement;
  tensor_active_percent?: Measurement;
  dram_active_percent?: Measurement;
  pcie_rx_bytes_s?: Measurement;
  pcie_tx_bytes_s?: Measurement;
  nvlink_rx_bytes_s?: Measurement;
  nvlink_tx_bytes_s?: Measurement;
  memory_temperature?: Measurement;
  xid_last?: Measurement;
}
export interface GPU {
  index: number;
  name: string;
  uuid?: string | null;
  driver?: string | null;
  utilization?: Measurement;
  memory_total_mb?: Measurement;
  memory_used_mb?: Measurement;
  memory_percent?: Measurement;
  temperature?: Measurement;
  power_w?: Measurement;
  power_limit_w?: Measurement;
  fan_percent?: Measurement;
  // Legacy collectors omit this flag; only explicit false means unreadable.
  processes_available?: boolean;
  processes: GPUProcess[];
  dcgm?: DCGMMetrics | null;
  nvml?: NVMLMetrics | null;
}
export interface Disk {
  mount: string;
  percent: number;
  used_bytes?: Measurement;
  total_bytes?: Measurement;
  available_bytes?: Measurement;
  fs_type?: string | null;
  inodes_total?: Measurement;
  inodes_free?: Measurement;
  inode_percent?: Measurement;
}
export interface BlockDevice {
  name: string;
  read_bytes_s?: Measurement;
  write_bytes_s?: Measurement;
  read_iops?: Measurement;
  write_iops?: Measurement;
  read_latency_ms?: Measurement;
  write_latency_ms?: Measurement;
  busy_percent?: Measurement;
  in_flight?: Measurement;
}
export interface SmartDevice {
  device: string;
  read_status: "ok" | "partial" | "standby" | "unavailable";
  source?: "smartctl" | "smartd" | "hwmon" | null;
  observed_at?: Measurement;
  model?: string | null;
  protocol?: string | null;
  passed?: boolean | null;
  prefail_now?: boolean | null;
  temperature_c?: Measurement;
  power_on_hours?: Measurement;
  power_cycles?: Measurement;
  reallocated_sectors?: Measurement;
  pending_sectors?: Measurement;
  uncorrectable_sectors?: Measurement;
  crc_errors?: Measurement;
  percentage_used?: Measurement;
  available_spare_percent?: Measurement;
  spare_threshold_percent?: Measurement;
  critical_warning?: Measurement;
  media_errors?: Measurement;
  unsafe_shutdowns?: Measurement;
  error_log_entries?: Measurement;
}
export interface SystemMetrics {
  cpu_percent?: Measurement;
  cpu_count?: Measurement;
  memory_percent?: Measurement;
  memory_used_bytes?: Measurement;
  memory_total_bytes?: Measurement;
  uptime_seconds?: Measurement;
  network_rx_bytes_s?: Measurement;
  network_tx_bytes_s?: Measurement;
  disk_read_bytes_s?: Measurement;
  disk_write_bytes_s?: Measurement;
  swap_percent?: Measurement;
  swap_used_bytes?: Measurement;
  swap_total_bytes?: Measurement;
  os?: string;
  kernel?: string;
  load?: number[];
  disks?: Disk[];
  disk_read_iops?: Measurement;
  disk_write_iops?: Measurement;
  block_device_count?: Measurement;
  block_devices?: BlockDevice[] | null;
  smart?: SmartDevice[] | null;
}
export interface Host {
  name: string;
  address: string;
  groups: string[];
  status: HostStatus;
  system: SystemMetrics;
  gpus: GPU[];
  gpu_provider?: GPUProvider;
  warnings?: string[];
  error?: string | null;
  checked_at?: Measurement;
  last_seen?: Measurement;
  collection_ms?: Measurement;
}
export interface Overview {
  hosts: Host[];
  server_time: number;
  last_cycle: number | null;
  interval: number;
  stale_after: number;
  retention_days: number;
  mode: "push" | "demo";
  demo: boolean;
  collecting: boolean;
}
export interface ProcessRow extends GPUProcess {
  host: string;
  address?: string;
  gpu: number;
  capacity?: Measurement;
}
export interface TimeRange {
  start: number;
  end: number;
}
export type HistoryMetric = "compute" | "memory" | "storage";
export type SeriesKey =
  | "gpu"
  | "cpu"
  | "gpu_memory"
  | "memory"
  | "disk_read_bytes_s"
  | "disk_write_bytes_s";
export interface HistoryPoint extends Partial<Record<SeriesKey, Measurement>> {
  ts: number;
}
export interface HistoryAggregate {
  samples?: number;
  avg_gpu?: Measurement;
  peak_gpu?: Measurement;
  avg_cpu?: Measurement;
  avg_gpu_memory?: Measurement;
  avg_memory?: Measurement;
  busy_gpu_hours?: Measurement;
  coverage?: Measurement;
  availability?: Measurement;
  avg_disk_read_bytes_s?: Measurement;
  avg_disk_write_bytes_s?: Measurement;
  avg_disk_read_iops?: Measurement;
  avg_disk_write_iops?: Measurement;
  peak_disk_busy_percent?: Measurement;
  peak_disk_temperature_c?: Measurement;
}
export interface History extends TimeRange {
  bucket_seconds: number;
  points: HistoryPoint[];
  stats: (HistoryAggregate & { host: string })[];
  aggregate: HistoryAggregate;
}
export interface AppState {
  overview: Overview | null;
  history: History | null;
  hours: number;
  custom: TimeRange | null;
  metric: HistoryMetric;
  historyHost: string;
  search: string;
  status: HostStatus | "all";
  processSearch: string;
  user: string;
  processPage: number;
  processPageSize: number;
  detail: string | null;
  detailGpu: string;
  pinned: string[];
  connected: boolean;
  lastSuccess: number;
  clockOffset: number;
  refreshing: boolean;
  historyRequest: number;
  historyCycle: number | null;
}
