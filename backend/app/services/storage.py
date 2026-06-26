from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

from app.core.config import get_settings
from app.models.schemas import Alert, CleanupQueueItem, OptimizationLog, SystemMetric


class Storage:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or get_settings().database_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def initialize(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    cpu_percent REAL NOT NULL,
                    memory_percent REAL NOT NULL,
                    memory_used_gb REAL NOT NULL,
                    memory_total_gb REAL NOT NULL,
                    disk_percent REAL NOT NULL,
                    disk_read_mb_s REAL NOT NULL,
                    disk_write_mb_s REAL NOT NULL,
                    net_upload_mb_s REAL NOT NULL,
                    net_download_mb_s REAL NOT NULL,
                    gpu_percent REAL,
                    payload TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON metrics(timestamp);

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    category TEXT NOT NULL,
                    message TEXT NOT NULL,
                    metadata TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS optimization_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT NOT NULL,
                    result TEXT NOT NULL,
                    details TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS cleanup_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    pid INTEGER NOT NULL,
                    process_name TEXT NOT NULL,
                    action TEXT NOT NULL,
                    result TEXT NOT NULL,
                    details TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ai_recommendations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    pid INTEGER NOT NULL,
                    process_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    confidence INTEGER NOT NULL,
                    risk_level TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    estimated_recovery TEXT NOT NULL,
                    payload TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS cleanup_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    pid INTEGER NOT NULL,
                    process_name TEXT NOT NULL,
                    cpu_percent REAL NOT NULL,
                    memory_mb REAL NOT NULL,
                    gpu_percent REAL,
                    estimated_recovery TEXT NOT NULL,
                    confidence INTEGER NOT NULL,
                    risk_level TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    status TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chat_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL
                );
                """
            )

    def save_metric(self, metric: SystemMetric) -> None:
        disk_percent = max((disk.percent for disk in metric.disks), default=0)
        gpu_values = [gpu.utilization for gpu in metric.gpus if gpu.utilization is not None]
        gpu_percent = max(gpu_values) if gpu_values else None
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO metrics (
                    timestamp, cpu_percent, memory_percent, memory_used_gb,
                    memory_total_gb, disk_percent, disk_read_mb_s, disk_write_mb_s,
                    net_upload_mb_s, net_download_mb_s, gpu_percent, payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    metric.timestamp.isoformat(),
                    metric.cpu_percent,
                    metric.memory_percent,
                    metric.memory_used_gb,
                    metric.memory_total_gb,
                    disk_percent,
                    metric.disk_io.read_mb_s,
                    metric.disk_io.write_mb_s,
                    metric.network.upload_mb_s,
                    metric.network.download_mb_s,
                    gpu_percent,
                    metric.model_dump_json(),
                ),
            )

    def save_alert(self, alert: Alert) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO alerts (timestamp, severity, category, message, metadata)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    alert.timestamp.isoformat(),
                    alert.severity,
                    alert.category,
                    alert.message,
                    json.dumps(alert.metadata),
                ),
            )
            return int(cursor.lastrowid)

    def save_log(self, log: OptimizationLog) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO optimization_logs (timestamp, action, target, result, details)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    log.timestamp.isoformat(),
                    log.action,
                    log.target,
                    log.result,
                    json.dumps(log.details),
                ),
            )
            return int(cursor.lastrowid)

    def get_history(self, limit: int = 240) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT timestamp, cpu_percent, memory_percent, disk_percent,
                       disk_read_mb_s, disk_write_mb_s, net_upload_mb_s,
                       net_download_mb_s, gpu_percent
                FROM metrics
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def get_alerts(self, limit: int = 100) -> list[Alert]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alerts ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            Alert(
                id=row["id"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                severity=row["severity"],
                category=row["category"],
                message=row["message"],
                metadata=json.loads(row["metadata"]),
            )
            for row in rows
        ]

    def get_logs(self, limit: int = 100) -> list[OptimizationLog]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM optimization_logs ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            OptimizationLog(
                id=row["id"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                action=row["action"],
                target=row["target"],
                result=row["result"],
                details=json.loads(row["details"]),
            )
            for row in rows
        ]

    def save_chat_message(self, role: str, content: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO chat_history (timestamp, role, content) VALUES (?, ?, ?)",
                (datetime.now().isoformat(), role, content),
            )

    def set_preference(self, key: str, value: dict | str | int | float | bool) -> None:
        payload = value if isinstance(value, str) else json.dumps(value)
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO user_preferences (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, payload, datetime.now().isoformat()),
            )

    def increment_preference_counter(self, key: str) -> int:
        current = 0
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM user_preferences WHERE key = ?", (key,)).fetchone()
            if row:
                try:
                    current = int(row["value"])
                except ValueError:
                    current = 0
            current += 1
            conn.execute(
                """
                INSERT INTO user_preferences (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, str(current), datetime.now().isoformat()),
            )
        return current

    def get_preferences(self) -> dict[str, str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value FROM user_preferences ORDER BY key").fetchall()
        return {row["key"]: row["value"] for row in rows}

    def get_chat_history(self, limit: int = 20) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT timestamp, role, content FROM chat_history ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def save_recommendations(self, recommendations: list[dict]) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM ai_recommendations")
            for item in recommendations:
                conn.execute(
                    """
                    INSERT INTO ai_recommendations (
                        timestamp, pid, process_name, category, confidence,
                        risk_level, reason, estimated_recovery, payload
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        datetime.now().isoformat(),
                        int(item.get("pid") or 0),
                        str(item.get("process_name") or item.get("name") or "unknown"),
                        str(item.get("category") or "background_application"),
                        int(item.get("confidence") or 50),
                        str(item.get("risk_level") or "medium"),
                        str(item.get("reason") or "No AI reason provided."),
                        str(item.get("estimated_recovery") or "Unknown"),
                        json.dumps(item),
                    ),
                )

    def get_recommendations(self, limit: int = 100) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ai_recommendations ORDER BY confidence DESC, timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload"])} for row in rows]

    def replace_cleanup_queue(self, items: list[CleanupQueueItem]) -> list[CleanupQueueItem]:
        with self.connect() as conn:
            conn.execute("UPDATE cleanup_queue SET status = 'removed' WHERE status = 'queued'")
            saved: list[CleanupQueueItem] = []
            for item in items:
                cursor = conn.execute(
                    """
                    INSERT INTO cleanup_queue (
                        timestamp, pid, process_name, cpu_percent, memory_mb,
                        gpu_percent, estimated_recovery, confidence, risk_level,
                        explanation, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.timestamp.isoformat(),
                        item.pid,
                        item.process_name,
                        item.cpu_percent,
                        item.memory_mb,
                        item.gpu_percent,
                        item.estimated_recovery,
                        item.confidence,
                        item.risk_level,
                        item.explanation,
                        item.status,
                    ),
                )
                saved.append(item.model_copy(update={"id": int(cursor.lastrowid)}))
        return saved

    def get_cleanup_queue(self, active_only: bool = True) -> list[CleanupQueueItem]:
        sql = "SELECT * FROM cleanup_queue"
        params: tuple = ()
        if active_only:
            sql += " WHERE status = ?"
            params = ("queued",)
        sql += " ORDER BY confidence DESC, memory_mb DESC"
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            CleanupQueueItem(
                id=row["id"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                pid=row["pid"],
                process_name=row["process_name"],
                cpu_percent=row["cpu_percent"],
                memory_mb=row["memory_mb"],
                gpu_percent=row["gpu_percent"],
                estimated_recovery=row["estimated_recovery"],
                confidence=row["confidence"],
                risk_level=row["risk_level"],
                explanation=row["explanation"],
                status=row["status"],
            )
            for row in rows
        ]

    def update_cleanup_status(self, item_id: int, status: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE cleanup_queue SET status = ? WHERE id = ?", (status, item_id))

    def save_cleanup_history(self, pid: int, process_name: str, action: str, result: str, details: dict) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO cleanup_history (timestamp, pid, process_name, action, result, details)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (datetime.now().isoformat(), pid, process_name, action, result, json.dumps(details)),
            )

    def prune_old_metrics(self) -> None:
        cutoff = datetime.now() - timedelta(days=get_settings().history_retention_days)
        with self.connect() as conn:
            conn.execute("DELETE FROM metrics WHERE timestamp < ?", (cutoff.isoformat(),))
