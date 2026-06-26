from __future__ import annotations

from datetime import datetime

from app.core.config import get_settings
from app.models.schemas import Alert, HealthReport, Insight, ProcessInfo, SystemMetric


class InsightEngine:
    def analyze(self, metric: SystemMetric, processes: list[ProcessInfo]) -> HealthReport:
        settings = get_settings()
        insights: list[Insight] = []
        alerts: list[Alert] = []

        top_cpu = max(processes, key=lambda process: process.cpu_percent, default=None)
        top_mem = max(processes, key=lambda process: process.memory_mb, default=None)
        max_disk = max((disk.percent for disk in metric.disks), default=0)
        max_gpu = max((gpu.utilization or 0 for gpu in metric.gpus), default=0)

        if metric.cpu_percent >= settings.cpu_alert_threshold:
            message = f"CPU usage is elevated at {metric.cpu_percent:.1f}%."
            insights.append(
                Insight(
                    severity="critical" if metric.cpu_percent >= 95 else "warning",
                    category="CPU",
                    title="High CPU utilization",
                    message=message,
                    recommendation=self._process_recommendation(top_cpu, "CPU"),
                    estimated_recovery=f"Up to {top_cpu.cpu_percent:.1f}% CPU" if top_cpu else None,
                )
            )
            alerts.append(self._alert("warning", "CPU", message, {"cpu": metric.cpu_percent}))

        if metric.memory_percent >= settings.memory_alert_threshold:
            recovery = f"{top_mem.memory_mb / 1024:.2f} GB RAM" if top_mem else None
            process_hint = f"{top_mem.name} is using {top_mem.memory_mb:.0f} MB." if top_mem else ""
            message = f"Memory usage is {metric.memory_percent:.1f}%. {process_hint}".strip()
            insights.append(
                Insight(
                    severity="critical" if metric.memory_percent >= 95 else "warning",
                    category="Memory",
                    title="Memory pressure detected",
                    message=message,
                    recommendation=self._process_recommendation(top_mem, "memory"),
                    estimated_recovery=recovery,
                )
            )
            alerts.append(self._alert("warning", "Memory", message, {"memory": metric.memory_percent}))

        if max_disk >= settings.disk_alert_threshold:
            disk = max(metric.disks, key=lambda item: item.percent)
            message = f"Disk {disk.mountpoint} is {disk.percent:.1f}% full with {disk.free_gb:.1f} GB free."
            insights.append(
                Insight(
                    severity="warning",
                    category="Disk",
                    title="Low disk headroom",
                    message=message,
                    recommendation="Review downloads, caches, and temporary files before running a cleanup.",
                    estimated_recovery="Depends on temporary-file volume",
                )
            )
            alerts.append(self._alert("warning", "Disk", message, {"mountpoint": disk.mountpoint}))

        if max_gpu >= settings.gpu_alert_threshold:
            gpu = max(metric.gpus, key=lambda item: item.utilization or 0)
            message = f"{gpu.name} utilization is {gpu.utilization:.1f}%."
            insights.append(
                Insight(
                    severity="warning",
                    category="GPU",
                    title="GPU saturation",
                    message=message,
                    recommendation="Check active rendering, gaming, ML, or video workloads before changing anything.",
                    estimated_recovery=None,
                )
            )

        if metric.disk_io.write_mb_s > 120 or metric.disk_io.read_mb_s > 120:
            insights.append(
                Insight(
                    severity="info",
                    category="Disk I/O",
                    title="Heavy disk activity",
                    message=f"Disk throughput is {metric.disk_io.read_mb_s:.1f} MB/s read and {metric.disk_io.write_mb_s:.1f} MB/s write.",
                    recommendation="Look for backups, indexing, installers, or large transfers in the process list.",
                    estimated_recovery=None,
                )
            )

        suspicious = [
            process
            for process in processes[:20]
            if process.cpu_percent > 25 and process.exe is None and process.username is not None
        ]
        if suspicious:
            process = suspicious[0]
            insights.append(
                Insight(
                    severity="warning",
                    category="Process",
                    title="Process needs review",
                    message=f"{process.name} is active but its executable path is unavailable.",
                    recommendation="Inspect the process details before terminating it. Access restrictions can also hide paths.",
                    estimated_recovery=f"{process.cpu_percent:.1f}% CPU",
                )
            )

        if not insights:
            insights.append(
                Insight(
                    severity="info",
                    category="Health",
                    title="System operating normally",
                    message="No resource bottlenecks are above configured thresholds.",
                    recommendation="Keep monitoring trends and review alerts after sustained workloads.",
                    estimated_recovery=None,
                )
            )

        score = self._score(metric, max_disk, max_gpu)
        summary = self._summary(score, metric, top_cpu, top_mem)
        return HealthReport(score=score, summary=summary, insights=insights, alerts=alerts)

    def _score(self, metric: SystemMetric, max_disk: float, max_gpu: float) -> int:
        penalties = (
            metric.cpu_percent * 0.25
            + metric.memory_percent * 0.3
            + max_disk * 0.2
            + max_gpu * 0.15
            + min(metric.disk_io.read_mb_s + metric.disk_io.write_mb_s, 200) * 0.05
        )
        return max(0, min(100, round(100 - penalties / 1.3)))

    def _summary(
        self,
        score: int,
        metric: SystemMetric,
        top_cpu: ProcessInfo | None,
        top_mem: ProcessInfo | None,
    ) -> str:
        if score >= 80:
            state = "healthy"
        elif score >= 55:
            state = "under moderate load"
        else:
            state = "resource constrained"
        cpu_hint = f"Top CPU process: {top_cpu.name} ({top_cpu.cpu_percent:.1f}%)." if top_cpu else ""
        mem_hint = f"Top memory process: {top_mem.name} ({top_mem.memory_mb / 1024:.2f} GB)." if top_mem else ""
        return (
            f"System is {state}. CPU {metric.cpu_percent:.1f}%, "
            f"RAM {metric.memory_percent:.1f}% ({metric.memory_used_gb:.1f}/{metric.memory_total_gb:.1f} GB). "
            f"{cpu_hint} {mem_hint}"
        ).strip()

    def _process_recommendation(self, process: ProcessInfo | None, resource: str) -> str:
        if process is None:
            return f"Review recently started applications and background services contributing to {resource} pressure."
        return (
            f"{process.name} is the leading {resource} consumer. Inspect it first; terminate only if you recognize it "
            "and have confirmed unsaved work is not at risk."
        )

    @staticmethod
    def _alert(severity: str, category: str, message: str, metadata: dict) -> Alert:
        return Alert(timestamp=datetime.now(), severity=severity, category=category, message=message, metadata=metadata)
