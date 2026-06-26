# SystemGuardian

SystemGuardian is a local AI System Monitoring & Self-Healing Agent. It runs entirely on `localhost`, streams real-time system telemetry to a web dashboard, stores historical metrics in SQLite, and provides safe optimization recommendations.

## Features

- Real-time CPU, per-core CPU, CPU frequency/temperature when available, RAM, swap, disk, disk I/O, network, active connections, uptime, OS, and hardware telemetry.
- GPU utilization, GPU memory, and temperature when local GPU providers expose the data.
- Searchable, filterable, sortable, paginated live process table with PID, status, CPU, memory, GPU, disk I/O, network I/O, start time, path, priority, and a details drawer.
- Confirmation-gated process termination and priority adjustment.
- Configurable protected-process policy via `PROTECTED_PROCESS_KEYWORDS`.
- Rule-based local AI insight engine for bottlenecks, abnormal usage, health summaries, suspicious patterns, and estimated recovery.
- OpenAI Responses API integration for process classification, cleanup queue generation, function/tool-calling chat, and health reports when `OPENAI_API_KEY` is configured.
- SQLite history for metrics, alerts, optimization logs, user decisions, AI recommendations, cleanup history, and chat history.
- WebSocket dashboard updates with no cloud dependency, telemetry, or external service.

## Architecture

```text
backend/
  app/
    api/              FastAPI REST routes
    core/             Configuration
    models/           Pydantic schemas
    services/         Monitoring, storage, AI insights, process actions
frontend/
  src/
    components/       Dashboard panels and process manager
    hooks/            WebSocket monitor hook
    lib/              API client
    types/            TypeScript contracts
scripts/              One-command startup helpers
```

## Requirements

- Python 3.10+
- Node.js 20+
- Windows, Linux, or macOS. Process priority support varies by OS and permissions.

## Install

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
cd frontend
npm install
```

## Run

Create a root `.env` file when you want cloud AI intelligence enabled.

For Groq:

```text
GROQ_API_KEY=your_groq_key_here
GROQ_MODEL=openai/gpt-oss-20b
```

For OpenAI:

```text
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-4.1-mini
```

Optional protected-process policy:

```text
PROTECTED_PROCESS_KEYWORDS=system,registry,wininit,winlogon,services,lsass,csrss,smss,svchost,dwm,explorer,defender,security,antivirus,firewall,driver,nvidia,amd,intel
```

From the project root:

```powershell
.\scripts\start.ps1
```

On Linux or macOS:

```bash
bash ./scripts/start.sh
```

Then open [http://127.0.0.1:5173](http://127.0.0.1:5173).

You can also run services separately:

```powershell
backend\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
cd frontend
npm run dev
```

## Safety Model

The app never automatically terminates processes. Process termination, priority changes, and cleanup actions require explicit user confirmation. Protected processes are blocked by application policy before termination is attempted, and the keyword list can be changed with `PROTECTED_PROCESS_KEYWORDS`.

## Database

SQLite database path:

```text
backend/data/monitor.db
```

Tables:

- `metrics`: time-series system metric snapshots.
- `alerts`: threshold and anomaly alerts.
- `optimization_logs`: confirmed local optimization actions.
- `user_preferences`: remembered ignored/terminated process decisions and configurable behavior.
- `cleanup_history`: process cleanup decisions.
- `ai_recommendations`: latest process classifications and recommendations.
- `cleanup_queue`: approval-required cleanup candidates.
- `chat_history`: assistant conversation memory.

## Future Enhancements

- Optional local LLM integration with Ollama for richer explanations.
- Configurable alert thresholds in the UI.
- Service restart catalog per OS.
- Retention policy controls and exportable daily summaries.
- Native tray app wrapper.
