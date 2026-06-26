from __future__ import annotations

import asyncio
import logging
import threading
from datetime import datetime

from app.models.schemas import Snapshot
from app.services.ai_engine import InsightEngine
from app.services.monitor import SystemMonitor
from app.services.openai_service import OpenAIService
from app.services.storage import Storage

logger = logging.getLogger(__name__)


class Runtime:
    def __init__(self) -> None:
        self.monitor = SystemMonitor()
        self.storage = Storage()
        self.insights = InsightEngine()
        self.openai = OpenAIService(self.storage)
        self._last_alerts: dict[str, datetime] = {}
        self._process_cache = []
        self._process_refreshing = False
        self._last_process_refresh: datetime | None = None

    def snapshot(self) -> Snapshot:
        metrics = self.monitor.collect_metrics()
        processes = self._get_cached_processes()
        health = self.insights.analyze(metrics, processes)
        self.storage.save_metric(metrics)
        for alert in health.alerts:
            key = f"{alert.category}:{alert.message[:40]}"
            previous = self._last_alerts.get(key)
            if previous is None or (datetime.now() - previous).total_seconds() > 300:
                alert.id = self.storage.save_alert(alert)
                self._last_alerts[key] = datetime.now()
        return Snapshot(
            metrics=metrics,
            processes=processes[:250],
            system=self.monitor.get_system_info(),
            health=health,
        )

    def _get_cached_processes(self):
        should_refresh = self._last_process_refresh is None or (datetime.now() - self._last_process_refresh).total_seconds() > 20
        if should_refresh and not self._process_refreshing:
            self._process_refreshing = True
            threading.Thread(target=self._refresh_processes, daemon=True).start()
        return self._process_cache

    def _refresh_processes(self) -> None:
        try:
            self._process_cache = self.monitor.get_processes()
            self._last_process_refresh = datetime.now()
        except Exception:
            logger.exception("Failed to refresh process cache")
        finally:
            self._process_refreshing = False

    async def stream(self, interval: float):
        while True:
            try:
                yield await asyncio.to_thread(self.snapshot)
            except Exception:
                logger.exception("Failed to collect system snapshot")
            await asyncio.sleep(interval)
