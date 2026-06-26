from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class DiskMetric(BaseModel):
    mountpoint: str
    device: str
    filesystem: str
    total_gb: float
    used_gb: float
    free_gb: float
    percent: float


class DiskIoMetric(BaseModel):
    read_mb_s: float
    write_mb_s: float
    read_count: int
    write_count: int


class NetworkMetric(BaseModel):
    upload_mb_s: float
    download_mb_s: float
    bytes_sent: int
    bytes_recv: int


class GpuMetric(BaseModel):
    id: int
    name: str
    utilization: float | None = None
    memory_used_mb: float | None = None
    memory_total_mb: float | None = None
    memory_percent: float | None = None
    temperature_c: float | None = None


class SystemMetric(BaseModel):
    timestamp: datetime
    cpu_percent: float
    cpu_per_core: list[float]
    cpu_frequency_mhz: float | None = None
    cpu_temperature_c: float | None = None
    memory_percent: float
    memory_used_gb: float
    memory_total_gb: float
    memory_available_gb: float
    memory_cached_gb: float | None = None
    swap_used_gb: float
    swap_total_gb: float
    swap_percent: float
    disks: list[DiskMetric]
    disk_io: DiskIoMetric
    network: NetworkMetric
    active_connections: int
    gpus: list[GpuMetric] = Field(default_factory=list)
    uptime_seconds: float


class ProcessInfo(BaseModel):
    pid: int
    name: str
    username: str | None = None
    status: str
    cpu_percent: float
    memory_percent: float
    memory_mb: float
    disk_read_mb: float
    disk_write_mb: float
    network_sent_mb: float = 0
    network_recv_mb: float = 0
    gpu_percent: float | None = None
    create_time: datetime | None = None
    exe: str | None = None
    command: str | None = None
    priority: str | None = None
    protected: bool = False


class SystemInfo(BaseModel):
    os: str
    os_version: str
    hostname: str
    architecture: str
    processor: str
    cpu_brand: str | None
    cpu_cores_physical: int | None
    cpu_cores_logical: int
    memory_total_gb: float
    boot_time: datetime
    python_version: str


class Insight(BaseModel):
    severity: Literal["info", "warning", "critical"]
    category: str
    title: str
    message: str
    recommendation: str
    estimated_recovery: str | None = None


class Alert(BaseModel):
    id: int | None = None
    timestamp: datetime
    severity: Literal["info", "warning", "critical"]
    category: str
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class HealthReport(BaseModel):
    score: int
    summary: str
    insights: list[Insight]
    alerts: list[Alert]


class Snapshot(BaseModel):
    metrics: SystemMetric
    processes: list[ProcessInfo]
    system: SystemInfo
    health: HealthReport


class ProcessActionRequest(BaseModel):
    pid: int
    confirm: bool = False


class ConfirmationRequest(BaseModel):
    confirm: bool = False


class PriorityRequest(BaseModel):
    pid: int
    priority: Literal["idle", "below_normal", "normal", "above_normal", "high"]
    confirm: bool = False


class OptimizationLog(BaseModel):
    id: int | None = None
    timestamp: datetime
    action: str
    target: str
    result: str
    details: dict[str, Any] = Field(default_factory=dict)


class AIRecommendation(BaseModel):
    id: int | None = None
    timestamp: datetime
    pid: int
    process_name: str
    category: Literal[
        "protected",
        "active_user_application",
        "background_application",
        "resource_hog",
        "recommended_cleanup",
    ]
    confidence: int = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high", "protected"]
    reason: str
    estimated_recovery: str
    payload: dict[str, Any] = Field(default_factory=dict)


class CleanupQueueItem(BaseModel):
    id: int | None = None
    timestamp: datetime
    pid: int
    process_name: str
    cpu_percent: float
    memory_mb: float
    gpu_percent: float | None = None
    estimated_recovery: str
    confidence: int = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high", "protected"]
    explanation: str
    status: Literal["queued", "removed", "terminated", "failed"] = "queued"


class AIChatMessage(BaseModel):
    role: Literal["user", "assistant", "tool"]
    content: str
    timestamp: datetime


class AIChatRequest(BaseModel):
    message: str


class AIChatResponse(BaseModel):
    message: str
    tool_results: list[dict[str, Any]] = Field(default_factory=list)
    cleanup_queue: list[CleanupQueueItem] = Field(default_factory=list)


class QueueActionRequest(BaseModel):
    item_ids: list[int] = Field(default_factory=list)
    confirm: bool = False
