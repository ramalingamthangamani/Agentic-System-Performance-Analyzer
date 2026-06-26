export type Severity = 'info' | 'warning' | 'critical';

export interface DiskMetric {
  mountpoint: string;
  device: string;
  filesystem: string;
  total_gb: number;
  used_gb: number;
  free_gb: number;
  percent: number;
}

export interface GpuMetric {
  id: number;
  name: string;
  utilization: number | null;
  memory_used_mb: number | null;
  memory_total_mb: number | null;
  memory_percent: number | null;
  temperature_c: number | null;
}

export interface SystemMetric {
  timestamp: string;
  cpu_percent: number;
  cpu_per_core: number[];
  cpu_frequency_mhz: number | null;
  cpu_temperature_c: number | null;
  memory_percent: number;
  memory_used_gb: number;
  memory_total_gb: number;
  memory_available_gb: number;
  memory_cached_gb: number | null;
  swap_used_gb: number;
  swap_total_gb: number;
  swap_percent: number;
  disks: DiskMetric[];
  disk_io: { read_mb_s: number; write_mb_s: number; read_count: number; write_count: number };
  network: { upload_mb_s: number; download_mb_s: number; bytes_sent: number; bytes_recv: number };
  active_connections: number;
  gpus: GpuMetric[];
  uptime_seconds: number;
}

export interface ProcessInfo {
  pid: number;
  name: string;
  username: string | null;
  status: string;
  cpu_percent: number;
  memory_percent: number;
  memory_mb: number;
  disk_read_mb: number;
  disk_write_mb: number;
  network_sent_mb: number;
  network_recv_mb: number;
  gpu_percent: number | null;
  create_time: string | null;
  exe: string | null;
  command: string | null;
  priority: string | null;
  protected: boolean;
}

export interface Insight {
  severity: Severity;
  category: string;
  title: string;
  message: string;
  recommendation: string;
  estimated_recovery: string | null;
}

export interface Alert {
  id: number | null;
  timestamp: string;
  severity: Severity;
  category: string;
  message: string;
  metadata: Record<string, unknown>;
}

export interface HealthReport {
  score: number;
  summary: string;
  insights: Insight[];
  alerts: Alert[];
}

export interface SystemInfo {
  os: string;
  os_version: string;
  hostname: string;
  architecture: string;
  processor: string;
  cpu_brand: string | null;
  cpu_cores_physical: number | null;
  cpu_cores_logical: number;
  memory_total_gb: number;
  boot_time: string;
  python_version: string;
}

export interface Snapshot {
  metrics: SystemMetric;
  processes: ProcessInfo[];
  system: SystemInfo;
  health: HealthReport;
}

export interface CleanupQueueItem {
  id: number | null;
  timestamp: string;
  pid: number;
  process_name: string;
  cpu_percent: number;
  memory_mb: number;
  gpu_percent: number | null;
  estimated_recovery: string;
  confidence: number;
  risk_level: 'low' | 'medium' | 'high' | 'protected';
  explanation: string;
  status: 'queued' | 'removed' | 'terminated' | 'failed';
}

export interface AIChatResponse {
  message: string;
  tool_results: Array<Record<string, unknown>>;
  cleanup_queue: CleanupQueueItem[];
}

export interface HistoryPoint {
  timestamp: string;
  cpu_percent: number;
  memory_percent: number;
  disk_percent: number;
  disk_read_mb_s: number;
  disk_write_mb_s: number;
  net_upload_mb_s: number;
  net_download_mb_s: number;
  gpu_percent: number | null;
}
