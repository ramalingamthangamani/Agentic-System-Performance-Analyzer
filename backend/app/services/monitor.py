from __future__ import annotations

import os
import platform
import socket
import sys
import time
from datetime import datetime

import cpuinfo
import psutil

from app.models.schemas import (
    DiskIoMetric,
    DiskMetric,
    GpuMetric,
    NetworkMetric,
    ProcessInfo,
    SystemInfo,
    SystemMetric,
)
from app.services.protection import is_protected_process


class SystemMonitor:
    def __init__(self) -> None:
        self._last_disk = psutil.disk_io_counters()
        self._last_net = psutil.net_io_counters()
        self._last_time = time.monotonic()
        self._system_info: SystemInfo | None = None
        psutil.cpu_percent(interval=None, percpu=True)

    def get_system_info(self) -> SystemInfo:
        if self._system_info is not None:
            return self._system_info
        virtual_memory = psutil.virtual_memory()
        info = cpuinfo.get_cpu_info()
        self._system_info = SystemInfo(
            os=platform.system(),
            os_version=platform.platform(),
            hostname=socket.gethostname(),
            architecture=platform.machine(),
            processor=platform.processor(),
            cpu_brand=info.get("brand_raw"),
            cpu_cores_physical=psutil.cpu_count(logical=False),
            cpu_cores_logical=psutil.cpu_count(logical=True) or os.cpu_count() or 1,
            memory_total_gb=round(virtual_memory.total / (1024**3), 2),
            boot_time=datetime.fromtimestamp(psutil.boot_time()),
            python_version=sys.version.split()[0],
        )
        return self._system_info

    def collect_metrics(self) -> SystemMetric:
        now = time.monotonic()
        elapsed = max(now - self._last_time, 0.001)
        memory = psutil.virtual_memory()
        swap = psutil.swap_memory()
        current_disk = psutil.disk_io_counters()
        current_net = psutil.net_io_counters()

        disk_io = DiskIoMetric(
            read_mb_s=self._rate_mb(current_disk.read_bytes, self._last_disk.read_bytes, elapsed),
            write_mb_s=self._rate_mb(current_disk.write_bytes, self._last_disk.write_bytes, elapsed),
            read_count=current_disk.read_count,
            write_count=current_disk.write_count,
        )
        network = NetworkMetric(
            upload_mb_s=self._rate_mb(current_net.bytes_sent, self._last_net.bytes_sent, elapsed),
            download_mb_s=self._rate_mb(current_net.bytes_recv, self._last_net.bytes_recv, elapsed),
            bytes_sent=current_net.bytes_sent,
            bytes_recv=current_net.bytes_recv,
        )

        self._last_disk = current_disk
        self._last_net = current_net
        self._last_time = now

        return SystemMetric(
            timestamp=datetime.now(),
            cpu_percent=psutil.cpu_percent(interval=None),
            cpu_per_core=psutil.cpu_percent(interval=None, percpu=True),
            cpu_frequency_mhz=self._cpu_frequency(),
            cpu_temperature_c=self._cpu_temperature(),
            memory_percent=memory.percent,
            memory_used_gb=round(memory.used / (1024**3), 2),
            memory_total_gb=round(memory.total / (1024**3), 2),
            memory_available_gb=round(memory.available / (1024**3), 2),
            memory_cached_gb=round(getattr(memory, "cached", 0) / (1024**3), 2) if hasattr(memory, "cached") else None,
            swap_used_gb=round(swap.used / (1024**3), 2),
            swap_total_gb=round(swap.total / (1024**3), 2),
            swap_percent=swap.percent,
            disks=self._collect_disks(),
            disk_io=disk_io,
            network=network,
            active_connections=self._active_connection_count(),
            gpus=self._collect_gpus(),
            uptime_seconds=time.time() - psutil.boot_time(),
        )

    def get_processes(self) -> list[ProcessInfo]:
        processes: list[ProcessInfo] = []
        for proc in psutil.process_iter(["pid", "name", "status", "create_time"]):
            try:
                info = proc.info
                create_time = info.get("create_time")
                memory_info = proc.memory_info()
                memory_mb = round(memory_info.rss / (1024**2), 1)
                cpu_percent = float(proc.cpu_percent(interval=None) or 0)
                memory_percent = round(float(proc.memory_percent() or 0), 2)
                try:
                    io = proc.io_counters()
                except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                    io = None
                exe = self._safe_process_value(proc.exe)
                command_parts = self._safe_process_value(proc.cmdline)
                command = " ".join(command_parts[:8]) if command_parts else None
                username = self._safe_process_value(proc.username)
                priority = self._priority_label(proc)
                processes.append(
                    ProcessInfo(
                        pid=int(info["pid"]),
                        name=info.get("name") or f"pid-{info['pid']}",
                        username=username,
                        status=info.get("status") or "unknown",
                        cpu_percent=cpu_percent,
                        memory_percent=memory_percent,
                        memory_mb=memory_mb,
                        disk_read_mb=round((io.read_bytes if io else 0) / (1024**2), 1),
                        disk_write_mb=round((io.write_bytes if io else 0) / (1024**2), 1),
                        network_sent_mb=0,
                        network_recv_mb=0,
                        gpu_percent=None,
                        create_time=datetime.fromtimestamp(create_time) if create_time else None,
                        exe=exe,
                        command=command,
                        priority=priority,
                        protected=self._looks_protected(info.get("name") or "", exe, command),
                    )
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
                continue
        return sorted(processes, key=lambda item: (item.cpu_percent, item.memory_mb), reverse=True)

    def _collect_disks(self) -> list[DiskMetric]:
        disks: list[DiskMetric] = []
        for partition in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(partition.mountpoint)
            except (PermissionError, OSError):
                continue
            disks.append(
                DiskMetric(
                    mountpoint=partition.mountpoint,
                    device=partition.device,
                    filesystem=partition.fstype,
                    total_gb=round(usage.total / (1024**3), 2),
                    used_gb=round(usage.used / (1024**3), 2),
                    free_gb=round(usage.free / (1024**3), 2),
                    percent=usage.percent,
                )
            )
        return disks

    def _collect_gpus(self) -> list[GpuMetric]:
        metrics: list[GpuMetric] = []
        try:
            import GPUtil

            for gpu in GPUtil.getGPUs():
                metrics.append(
                    GpuMetric(
                        id=gpu.id,
                        name=gpu.name,
                        utilization=round(gpu.load * 100, 1) if gpu.load is not None else None,
                        memory_used_mb=round(gpu.memoryUsed, 1),
                        memory_total_mb=round(gpu.memoryTotal, 1),
                        memory_percent=round(gpu.memoryUtil * 100, 1) if gpu.memoryUtil is not None else None,
                        temperature_c=gpu.temperature,
                    )
                )
        except Exception:
            return metrics
        return metrics

    def _cpu_frequency(self) -> float | None:
        try:
            frequency = psutil.cpu_freq()
            return round(frequency.current, 1) if frequency else None
        except Exception:
            return None

    def _cpu_temperature(self) -> float | None:
        try:
            temperatures = psutil.sensors_temperatures()
        except Exception:
            return None
        for entries in temperatures.values():
            for entry in entries:
                if entry.current is not None:
                    return round(float(entry.current), 1)
        return None

    def _active_connection_count(self) -> int:
        try:
            return len(psutil.net_connections(kind="inet"))
        except (psutil.AccessDenied, OSError):
            return 0

    def _safe_process_value(self, getter):
        try:
            return getter()
        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
            return None

    def _priority_label(self, proc: psutil.Process) -> str | None:
        try:
            value = proc.nice()
        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
            return None
        if platform.system() == "Windows":
            mapping = {
                psutil.IDLE_PRIORITY_CLASS: "idle",
                psutil.BELOW_NORMAL_PRIORITY_CLASS: "below_normal",
                psutil.NORMAL_PRIORITY_CLASS: "normal",
                psutil.ABOVE_NORMAL_PRIORITY_CLASS: "above_normal",
                psutil.HIGH_PRIORITY_CLASS: "high",
            }
            return mapping.get(value, str(value))
        if value >= 15:
            return "idle"
        if value >= 5:
            return "below_normal"
        if value == 0:
            return "normal"
        if value <= -5:
            return "high"
        return "above_normal"

    def _looks_protected(self, name: str, exe: str | None, command: str | None) -> bool:
        return is_protected_process(name, exe, command)

    @staticmethod
    def _rate_mb(current: int, previous: int, elapsed: float) -> float:
        return round(max(current - previous, 0) / elapsed / (1024**2), 2)
