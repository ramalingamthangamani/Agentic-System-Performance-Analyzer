from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from openai import OpenAI

from app.core.config import get_settings
from app.models.schemas import CleanupQueueItem, ProcessInfo, SystemMetric
from app.services.process_manager import ProcessManager
from app.services.protection import is_protected_process
from app.services.storage import Storage

class OpenAIService:
    def __init__(self, storage: Storage) -> None:
        self.settings = get_settings()
        self.storage = storage
        self.client = (
            OpenAI(api_key=self.settings.llm_api_key, base_url=self.settings.llm_base_url)
            if self.settings.llm_api_key
            else None
        )

    @property
    def available(self) -> bool:
        return self.client is not None

    def classify_processes(self, metric: SystemMetric, processes: list[ProcessInfo]) -> list[dict[str, Any]]:
        summarized = self._summarize_processes(processes, limit=20)
        fallback = self._fallback_recommendations(processes)
        if not self.client:
            self.storage.save_recommendations(fallback)
            return fallback

        prompt = {
            "system_metrics": {
                "cpu_percent": metric.cpu_percent,
                "memory_percent": metric.memory_percent,
                "memory_used_gb": metric.memory_used_gb,
                "disk_read_mb_s": metric.disk_io.read_mb_s,
                "disk_write_mb_s": metric.disk_io.write_mb_s,
                "gpu_percent": max((gpu.utilization or 0 for gpu in metric.gpus), default=0),
            },
            "processes": summarized,
            "protected_keywords": self.settings.protected_keywords,
        }
        instructions = (
            "You are AI AGENT's process classification engine. Classify local PC processes for a safe "
            "optimization dashboard. Never recommend terminating protected OS, security, driver, shell, GPU, "
            "or unknown-critical processes. Only classify a process as 'recommended_cleanup' if it is a non-essential background app (like an idle browser tab, updater, or game launcher) consuming high resources. If unsure, classify as 'background_application'. "
            "Return compact JSON only with a top-level recommendations array. "
            "Each item must include pid, process_name, category, confidence, risk_level, reason, estimated_recovery."
        )
        try:
            response = self.client.responses.create(
                model=self.settings.llm_model,
                instructions=instructions,
                input=json.dumps(prompt),
            )
            parsed = self._extract_json(response.output_text)
            recommendations = parsed.get("recommendations", []) if isinstance(parsed, dict) else []
            clean = self._normalize_recommendations(recommendations, processes)
            self.storage.save_recommendations(clean)
            return clean
        except Exception as exc:
            fallback[0:0] = [
                {
                    "pid": 0,
                    "process_name": "OpenAI analysis",
                    "category": "background_application",
                    "confidence": 50,
                    "risk_level": "medium",
                    "reason": f"OpenAI request failed, using local heuristic recommendations: {exc}",
                    "estimated_recovery": "Unknown",
                }
            ]
            self.storage.save_recommendations(fallback)
            return fallback

    def build_cleanup_queue(self, metric: SystemMetric, processes: list[ProcessInfo]) -> list[CleanupQueueItem]:
        recommendations = self.classify_processes(metric, processes)
        by_pid = {process.pid: process for process in processes}
        items: list[CleanupQueueItem] = []
        for recommendation in recommendations:
            if recommendation.get("category") != "recommended_cleanup":
                continue
            if recommendation.get("risk_level") in {"high", "protected"}:
                continue
            if int(recommendation.get("confidence") or 0) < 80:
                continue
            pid = int(recommendation.get("pid") or 0)
            process = by_pid.get(pid)
            if process is None or self.is_protected(process):
                continue
            items.append(
                CleanupQueueItem(
                    timestamp=datetime.now(),
                    pid=process.pid,
                    process_name=process.name,
                    cpu_percent=process.cpu_percent,
                    memory_mb=process.memory_mb,
                    gpu_percent=None,
                    estimated_recovery=str(recommendation.get("estimated_recovery") or f"{process.memory_mb:.0f} MB RAM"),
                    confidence=int(recommendation.get("confidence") or 50),
                    risk_level=recommendation.get("risk_level") or "medium",
                    explanation=str(recommendation.get("reason") or "Recommended by AI analysis."),
                )
            )
        return self.storage.replace_cleanup_queue(items)

    def chat(self, message: str, runtime: Any) -> dict[str, Any]:
        self.storage.save_chat_message("user", message)
        if not self.client:
            return self._local_chat_response(message, runtime, "OpenAI is not configured. Add OPENAI_API_KEY to .env and restart the backend.")

        history = self.storage.get_chat_history(limit=4)
        input_items: list[Any] = [
            {
                "role": item["role"] if item["role"] in {"user", "assistant"} else "assistant",
                "content": self._compact_text(item["content"], 800),
            }
            for item in history
        ]
        input_items.append({"role": "user", "content": message})

        instructions = (
            "You are AI AGENT, a careful local PC management copilot. "
            "Use tools to inspect metrics and processes before giving optimization advice. "
            "If the user asks 'What task can be removed?' or 'Build cleanup queue', you MUST use the `create_cleanup_queue` tool to find removable tasks and add them to the queue, then tell the user what was added. "
            "If asked to 'Analyze my PC', use `analyze_resource_usage` and explain the system health. "
            "If asked 'Show memory hogs', use `scan_processes` to list top RAM users. "
            "You must never terminate processes or clear files without explicit user approval. "
            "If the user requests termination, explain that UI confirmation is required. "
            "IMPORTANT: When calling tools, you MUST output standard JSON. NEVER use XML tags like <function=name />."
        )

        tool_results: list[dict[str, Any]] = []
        try:
            response = self.client.responses.create(
                model=self.settings.llm_model,
                instructions=instructions,
                tools=self._tool_definitions(),
                input=input_items,
            )

            for _ in range(3):
                calls = [item for item in response.output if getattr(item, "type", None) == "function_call"]
                if not calls:
                    break
                input_items += response.output
                for call in calls:
                    result = self._execute_tool(call.name, self._load_arguments(call.arguments), runtime)
                    tool_results.append({"tool": call.name, "result": result})
                    input_items.append(
                        {
                            "type": "function_call_output",
                            "call_id": call.call_id,
                            "output": json.dumps(result, default=str),
                        }
                    )
                response = self.client.responses.create(
                    model=self.settings.llm_model,
                    instructions=instructions,
                    tools=self._tool_definitions(),
                    input=input_items,
                )
            reply = response.output_text or "I checked the available tools, but no final response was generated."
        except Exception as exc:
            return self._local_chat_response(message, runtime, f"OpenAI request failed, so AI AGENT used local analysis instead: {exc}")
        self.storage.save_chat_message("assistant", reply)
        return {"message": reply, "tool_results": tool_results, "cleanup_queue": self.storage.get_cleanup_queue()}

    def _execute_tool(self, name: str, args: dict[str, Any], runtime: Any) -> dict[str, Any]:
        if name == "scan_processes":
            return {"processes": self._summarize_processes(runtime.monitor.get_processes(), limit=15)}
        if name == "scan_system_metrics":
            return runtime.monitor.collect_metrics().model_dump(mode="json")
        if name == "analyze_resource_usage":
            snapshot = runtime.snapshot()
            return snapshot.health.model_dump(mode="json")
        if name == "create_cleanup_queue":
            snapshot = runtime.snapshot()
            queue = self.build_cleanup_queue(snapshot.metrics, snapshot.processes)
            return {"queued": [item.model_dump(mode="json") for item in queue]}
        if name == "terminate_process":
            return {"requires_confirmation": True, "pid": args.get("pid"), "message": "Use the cleanup queue or process table confirmation to terminate this process."}
        if name == "terminate_cleanup_queue":
            return {"requires_confirmation": True, "message": "The cleanup queue can only be terminated after explicit user confirmation."}
        if name == "get_alerts":
            return {"alerts": [alert.model_dump(mode="json") for alert in runtime.storage.get_alerts(limit=20)]}
        if name == "generate_health_report":
            snapshot = runtime.snapshot()
            return snapshot.health.model_dump(mode="json")
        if name == "optimize_system":
            snapshot = runtime.snapshot()
            queue = self.build_cleanup_queue(snapshot.metrics, snapshot.processes)
            return {
                "summary": snapshot.health.summary,
                "health_score": snapshot.health.score,
                "cleanup_queue": [item.model_dump(mode="json") for item in queue],
                "approval_required": True,
            }
        if name == "clear_temp_files":
            return ProcessManager(runtime.storage).clear_temp_files(confirm=False)
        if name == "restart_service":
            return {"requires_confirmation": True, "service": args.get("service_name"), "message": "Service restart is advisory-only in this build."}
        return {"error": f"Unknown tool: {name}"}

    def _local_chat_response(self, message: str, runtime: Any, prefix: str | None = None) -> dict[str, Any]:
        snapshot = runtime.snapshot()
        processes = snapshot.processes or runtime.monitor.get_processes()
        lowered = message.lower()
        queue: list[CleanupQueueItem] = []
        if any(term in lowered for term in ("remove", "cleanup", "optimize", "unnecessary", "task", "queue")):
            queue = self.build_cleanup_queue(snapshot.metrics, processes)

        top_memory = sorted(processes, key=lambda process: process.memory_mb, reverse=True)[:5]
        top_cpu = sorted(processes, key=lambda process: process.cpu_percent, reverse=True)[:5]

        lines = []
        if prefix:
            lines.append(prefix)
        lines.extend(
            [
                f"Health score: {snapshot.health.score}/100.",
                f"Current load: CPU {snapshot.metrics.cpu_percent:.1f}%, RAM {snapshot.metrics.memory_percent:.1f}%.",
                "Top memory tasks:",
            ]
        )
        lines.extend(f"- {process.name} ({process.pid}): {process.memory_mb:.0f} MB RAM, {process.cpu_percent:.1f}% CPU" for process in top_memory)
        lines.append("Top CPU tasks:")
        lines.extend(f"- {process.name} ({process.pid}): {process.cpu_percent:.1f}% CPU, {process.memory_mb:.0f} MB RAM" for process in top_cpu)
        if queue:
            lines.append(f"Cleanup queue updated with {len(queue)} safer candidate(s). Review and approve before terminating anything.")
        else:
            lines.append("No safe cleanup candidate was added yet. Protected/system processes remain blocked.")

        reply = "\n".join(lines)
        self.storage.save_chat_message("assistant", reply)
        return {
            "message": reply,
            "tool_results": [{"tool": "local_analysis", "result": {"health_score": snapshot.health.score, "cleanup_items": len(queue)}}],
            "cleanup_queue": self.storage.get_cleanup_queue(),
        }

    def _compact_text(self, text: str, limit: int) -> str:
        if len(text) <= limit:
            return text
        return text[:limit] + "\n...[truncated]"

    def _tool_definitions(self) -> list[dict[str, Any]]:
        no_args = {
            "type": "object",
            "properties": {"dummy": {"type": "boolean", "description": "Always set to true"}},
            "required": ["dummy"],
            "additionalProperties": False,
        }
        return [
            {"type": "function", "name": "scan_processes", "description": "Scan running processes and resource usage.", "parameters": no_args},
            {"type": "function", "name": "scan_system_metrics", "description": "Scan live CPU, RAM, disk, GPU, and network metrics.", "parameters": no_args},
            {"type": "function", "name": "analyze_resource_usage", "description": "Generate a local health analysis from current metrics.", "parameters": no_args},
            {"type": "function", "name": "create_cleanup_queue", "description": "Create a safe recommended cleanup queue without terminating anything.", "parameters": no_args},
            {"type": "function", "name": "terminate_cleanup_queue", "description": "Request cleanup queue termination. Always requires confirmation.", "parameters": no_args},
            {"type": "function", "name": "get_alerts", "description": "Get recent system alerts.", "parameters": no_args},
            {"type": "function", "name": "generate_health_report", "description": "Generate a current system health report.", "parameters": no_args},
            {"type": "function", "name": "optimize_system", "description": "Analyze the PC and build an approval-required optimization plan.", "parameters": no_args},
            {"type": "function", "name": "clear_temp_files", "description": "Request temp cleanup. Always requires confirmation.", "parameters": no_args},
            {
                "type": "function",
                "name": "terminate_process",
                "description": "Request termination of a process. Always requires confirmation.",
                "parameters": {"type": "object", "properties": {"pid": {"type": "integer"}}, "required": ["pid"], "additionalProperties": False},
            },
            {
                "type": "function",
                "name": "restart_service",
                "description": "Request restart of a service. Always requires confirmation.",
                "parameters": {"type": "object", "properties": {"service_name": {"type": "string"}}, "required": ["service_name"], "additionalProperties": False},
            },
        ]

    def _summarize_processes(self, processes: list[ProcessInfo], limit: int) -> list[dict[str, Any]]:
        ranked = sorted(processes, key=lambda p: (p.memory_mb, p.cpu_percent), reverse=True)[:limit]
        return [
            {
                "pid": process.pid,
                "name": process.name,
                "cpu_percent": process.cpu_percent,
                "memory_mb": process.memory_mb,
                "gpu_percent": process.gpu_percent,
                "disk_read_mb": process.disk_read_mb,
                "disk_write_mb": process.disk_write_mb,
                "network_sent_mb": process.network_sent_mb,
                "network_recv_mb": process.network_recv_mb,
                "status": process.status,
                "path": process.exe,
                "protected_hint": process.protected or self.is_protected(process),
            }
            for process in ranked
        ]

    def _fallback_recommendations(self, processes: list[ProcessInfo]) -> list[dict[str, Any]]:
        recommendations: list[dict[str, Any]] = []
        for process in sorted(processes, key=lambda p: (p.memory_mb, p.cpu_percent), reverse=True)[:30]:
            protected = self.is_protected(process)
            category = "protected" if protected else "background_application"
            risk = "protected" if protected else "medium"
            if not protected and (process.memory_mb > 600 or process.cpu_percent > 15):
                category = "recommended_cleanup" if self._looks_like_optional_app(process) else "resource_hog"
                risk = "low" if category == "recommended_cleanup" else "medium"
            recommendations.append(
                {
                    "pid": process.pid,
                    "process_name": process.name,
                    "category": category,
                    "confidence": 85 if category == "recommended_cleanup" else 55,
                    "risk_level": risk,
                    "reason": "Local heuristic based on resource usage and process-name safety rules.",
                    "estimated_recovery": f"{process.memory_mb:.0f} MB RAM, {process.cpu_percent:.1f}% CPU",
                }
            )
        return recommendations

    def _normalize_recommendations(self, recommendations: list[dict[str, Any]], processes: list[ProcessInfo]) -> list[dict[str, Any]]:
        by_pid = {process.pid: process for process in processes}
        normalized: list[dict[str, Any]] = []
        allowed_categories = {"protected", "active_user_application", "background_application", "resource_hog", "recommended_cleanup"}
        for item in recommendations[:80]:
            pid = int(item.get("pid") or 0)
            process = by_pid.get(pid)
            if process and self.is_protected(process):
                item["category"] = "protected"
                item["risk_level"] = "protected"
            category = item.get("category") if item.get("category") in allowed_categories else "background_application"
            risk = item.get("risk_level") if item.get("risk_level") in {"low", "medium", "high", "protected"} else "medium"
            normalized.append(
                {
                    "pid": pid,
                    "process_name": str(item.get("process_name") or (process.name if process else "unknown")),
                    "category": category,
                    "confidence": max(0, min(100, int(item.get("confidence") or 50))),
                    "risk_level": risk,
                    "reason": str(item.get("reason") or "AI classified this process from local telemetry."),
                    "estimated_recovery": str(item.get("estimated_recovery") or "Unknown"),
                }
            )
        return normalized

    def is_protected(self, process: ProcessInfo) -> bool:
        return is_protected_process(process.name, process.exe, process.command)

    def _looks_like_optional_app(self, process: ProcessInfo) -> bool:
        text = (process.name or "").lower()
        optional = ("chrome", "discord", "steam", "epic", "launcher", "teams", "slack", "spotify", "onedrive", "updater")
        return any(word in text for word in optional)

    def _extract_json(self, text: str) -> Any:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
            cleaned = re.sub(r"```$", "", cleaned).strip()
        return json.loads(cleaned)

    def _load_arguments(self, arguments: str | dict[str, Any] | None) -> dict[str, Any]:
        if arguments is None:
            return {}
        if isinstance(arguments, dict):
            return arguments
        try:
            return json.loads(arguments)
        except json.JSONDecodeError:
            return {}
