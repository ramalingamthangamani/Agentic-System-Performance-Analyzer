from __future__ import annotations

import os
import platform
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

from app.models.schemas import OptimizationLog
from app.services.protection import is_protected_process
from app.services.storage import Storage


class ProcessManager:
    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    def terminate(self, pid: int, confirm: bool) -> dict[str, Any]:
        if not confirm:
            return {"requires_confirmation": True, "message": "Termination requires explicit confirmation."}
        proc = psutil.Process(pid)
        name = proc.name()
        if self._is_protected(proc):
            result = {"result": "blocked_protected", "pid": pid, "name": name, "message": "Protected processes cannot be terminated by AI AGENT."}
            self._log("terminate_process", f"{name} ({pid})", "blocked_protected", result)
            return result
        memory_mb = proc.memory_info().rss / (1024**2)
        proc.terminate()
        try:
            proc.wait(timeout=5)
            result = "terminated"
        except psutil.TimeoutExpired:
            result = "termination_requested"
        self._log("terminate_process", f"{name} ({pid})", result, {"memory_mb": round(memory_mb, 1)})
        self.storage.save_cleanup_history(pid, name, "terminate", result, {"memory_mb": round(memory_mb, 1)})
        self.storage.increment_preference_counter(f"terminated:{name.lower()}")
        return {"result": result, "pid": pid, "name": name, "estimated_memory_recovery_mb": round(memory_mb, 1)}

    def set_priority(self, pid: int, priority: str, confirm: bool) -> dict[str, Any]:
        if not confirm:
            return {"requires_confirmation": True, "message": "Priority changes require explicit confirmation."}
        proc = psutil.Process(pid)
        priority_value = self._priority_value(priority)
        proc.nice(priority_value)
        self._log("set_priority", f"{proc.name()} ({pid})", "updated", {"priority": priority})
        return {"result": "updated", "pid": pid, "priority": priority}

    def clear_temp_files(self, confirm: bool) -> dict[str, Any]:
        if not confirm:
            return {"requires_confirmation": True, "message": "Temporary-file cleanup requires confirmation."}
        temp_dir = Path(tempfile.gettempdir())
        removed_bytes = 0
        removed_files = 0
        for path in temp_dir.iterdir():
            try:
                if path.is_file():
                    removed_bytes += path.stat().st_size
                    path.unlink()
                    removed_files += 1
                elif path.is_dir():
                    size = self._dir_size(path)
                    shutil.rmtree(path)
                    removed_bytes += size
                    removed_files += 1
            except (PermissionError, OSError):
                continue
        details = {"removed_files": removed_files, "removed_mb": round(removed_bytes / (1024**2), 1)}
        self._log("clear_temp_files", str(temp_dir), "completed", details)
        return {"result": "completed", **details}

    def find_unresponsive(self) -> list[dict[str, Any]]:
        stalled: list[dict[str, Any]] = []
        for proc in psutil.process_iter(["pid", "name", "status", "cpu_percent"]):
            try:
                if proc.info.get("status") == psutil.STATUS_STOPPED:
                    stalled.append(proc.info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return stalled

    def _priority_value(self, priority: str) -> int:
        if platform.system() == "Windows":
            mapping = {
                "idle": psutil.IDLE_PRIORITY_CLASS,
                "below_normal": psutil.BELOW_NORMAL_PRIORITY_CLASS,
                "normal": psutil.NORMAL_PRIORITY_CLASS,
                "above_normal": psutil.ABOVE_NORMAL_PRIORITY_CLASS,
                "high": psutil.HIGH_PRIORITY_CLASS,
            }
            return mapping[priority]
        mapping = {"idle": 19, "below_normal": 10, "normal": 0, "above_normal": -5, "high": -10}
        return mapping[priority]

    def _dir_size(self, path: Path) -> int:
        total = 0
        for root, _, files in os.walk(path):
            for filename in files:
                try:
                    total += (Path(root) / filename).stat().st_size
                except OSError:
                    continue
        return total

    def _is_protected(self, proc: psutil.Process) -> bool:
        try:
            parts = [proc.name(), proc.exe(), " ".join(proc.cmdline())]
        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
            try:
                parts = [proc.name()]
            except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                return True
        return is_protected_process(parts[0], parts[1] if len(parts) > 1 else None, parts[2] if len(parts) > 2 else None)

    def _log(self, action: str, target: str, result: str, details: dict[str, Any]) -> None:
        self.storage.save_log(
            OptimizationLog(
                timestamp=datetime.now(),
                action=action,
                target=target,
                result=result,
                details=details,
            )
        )
