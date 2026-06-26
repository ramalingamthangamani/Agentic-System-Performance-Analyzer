from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.models.schemas import AIChatRequest, ConfirmationRequest, PriorityRequest, ProcessActionRequest, QueueActionRequest
from app.services.process_manager import ProcessManager
from app.services.runtime import Runtime

router = APIRouter()


def get_runtime() -> Runtime:
    from app.main import runtime

    return runtime


@router.get("/snapshot")
def snapshot():
    return get_runtime().snapshot()


@router.get("/system")
def system():
    return get_runtime().monitor.get_system_info()


@router.get("/processes")
def processes():
    return get_runtime().monitor.get_processes()


@router.get("/history")
def history(limit: int = 240):
    return get_runtime().storage.get_history(limit=min(max(limit, 10), 2000))


@router.get("/alerts")
def alerts(limit: int = 100):
    return get_runtime().storage.get_alerts(limit=min(max(limit, 1), 500))


@router.get("/optimization-logs")
def optimization_logs(limit: int = 100):
    return get_runtime().storage.get_logs(limit=min(max(limit, 1), 500))


@router.get("/ai/status")
def ai_status():
    runtime = get_runtime()
    return {
        "configured": runtime.openai.available,
        "model": runtime.openai.settings.llm_model,
        "provider": runtime.openai.settings.llm_provider,
    }


@router.get("/ai/memory")
def ai_memory():
    return get_runtime().storage.get_preferences()


@router.post("/ai/analyze")
def ai_analyze():
    runtime = get_runtime()
    snapshot = runtime.snapshot()
    recommendations = runtime.openai.classify_processes(snapshot.metrics, snapshot.processes)
    return {"recommendations": recommendations}


@router.post("/ai/chat")
def ai_chat(request: AIChatRequest):
    try:
        return get_runtime().openai.chat(request.message, get_runtime())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/ai/recommendations")
def ai_recommendations(limit: int = 100):
    return get_runtime().storage.get_recommendations(limit=min(max(limit, 1), 500))


@router.post("/cleanup-queue/build")
def build_cleanup_queue():
    runtime = get_runtime()
    snapshot = runtime.snapshot()
    return runtime.openai.build_cleanup_queue(snapshot.metrics, snapshot.processes)


@router.get("/cleanup-queue")
def cleanup_queue():
    return get_runtime().storage.get_cleanup_queue()


@router.post("/cleanup-queue/remove")
def remove_cleanup_items(request: QueueActionRequest):
    runtime = get_runtime()
    ids = set(request.item_ids)
    for item in runtime.storage.get_cleanup_queue():
        if not ids or (item.id in ids):
            runtime.storage.update_cleanup_status(item.id or 0, "removed")
            runtime.storage.increment_preference_counter(f"ignored:{item.process_name.lower()}")
    return runtime.storage.get_cleanup_queue()


@router.post("/cleanup-queue/terminate")
def terminate_cleanup_queue(request: QueueActionRequest):
    runtime = get_runtime()
    if not request.confirm:
        return {"requires_confirmation": True, "message": "Cleanup queue termination requires confirmation."}
    manager = ProcessManager(runtime.storage)
    results = []
    ids = set(request.item_ids)
    for item in runtime.storage.get_cleanup_queue():
        if ids and item.id not in ids:
            continue
        try:
            process = next((proc for proc in runtime.monitor.get_processes() if proc.pid == item.pid), None)
            if process and runtime.openai.is_protected(process):
                runtime.storage.update_cleanup_status(item.id or 0, "failed")
                results.append({"pid": item.pid, "process_name": item.process_name, "result": "blocked_protected"})
                continue
            result = manager.terminate(item.pid, confirm=True)
            runtime.storage.update_cleanup_status(item.id or 0, "terminated")
            runtime.storage.save_cleanup_history(item.pid, item.process_name, "terminate", str(result.get("result")), result)
            runtime.storage.increment_preference_counter(f"terminated:{item.process_name.lower()}")
            results.append(result)
        except Exception as exc:
            runtime.storage.update_cleanup_status(item.id or 0, "failed")
            results.append({"pid": item.pid, "process_name": item.process_name, "result": "failed", "error": str(exc)})
    return {"results": results, "cleanup_queue": runtime.storage.get_cleanup_queue()}


@router.post("/processes/terminate")
def terminate(request: ProcessActionRequest):
    try:
        manager = ProcessManager(get_runtime().storage)
        return manager.terminate(request.pid, request.confirm)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/processes/priority")
def priority(request: PriorityRequest):
    try:
        manager = ProcessManager(get_runtime().storage)
        return manager.set_priority(request.pid, request.priority, request.confirm)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/self-healing/clear-temp")
def clear_temp(request: ConfirmationRequest):
    manager = ProcessManager(get_runtime().storage)
    return manager.clear_temp_files(request.confirm)


@router.get("/self-healing/unresponsive")
def unresponsive():
    manager = ProcessManager(get_runtime().storage)
    return manager.find_unresponsive()
