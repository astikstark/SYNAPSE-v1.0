# SYNAPSE v1.0

SYNAPSE is a Windows-focused assistant and task-automation app that runs with cloud models, local Ollama models, or both. It combines a React frontend, a FastAPI and LangGraph backend, 8 domain agents, 10 app integration plugins, 4-layer memory, and a Windows `local_agent` service for system stats and local commands.

## Architecture Overview

```text
React 18 HUD (Vite + Tailwind + Three.js + React Flow + Recharts)
        │  REST (/api/*) + WebSockets (/ws/events, /ws/agents, /ws/system)
        ▼
FastAPI Backend (JWT Auth, Fernet Vault, PermissionEngine, PromptGuard)
  ├── Intelligence Engine (ModelRouter: Gemini / OpenAI / Anthropic / Ollama)
  ├── LangGraph Orchestrator (8 Specialized Agents + Approval Interrupts)
  ├── 4-Layer Memory (Short-Term Redis, Long-Term Postgres, Semantic ChromaDB, Procedural)
  ├── Automation Studio & Celery Beat/Worker Scheduler
  └── PluginRegistry (Gmail, Calendar, Drive, GitHub, Notion, Spotify, Slack, Discord, Outlook, OneDrive)
        │  Authenticated HTTP + Telemetry Push (X-Synapse-Agent-Token)
        ▼
Windows Local Agent (psutil, pynvml GPU/VRAM, watchdog, Document/OCR, Risk-Gated Commands, Voice Pipeline)
```

## Quick Launch (Windows)

Double-click `LAUNCH_SYNAPSE.bat` or run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\launch_hud.ps1
```

This starts `local_agent`, launches the FastAPI server with the built React frontend at `http://127.0.0.1:8000`, and opens it in your default browser.

## Local Development Setup

### 1. Environment Variables
Copy `.env.example` to `.env`, or run `scripts/deploy_windows.ps1 -LocalOnly` to generate `JWT_SECRET_KEY`, `FERNET_ENCRYPTION_KEY`, and `LOCAL_AGENT_TOKEN`.

```powershell
Copy-Item .env.example .env
```

### 2. Backend & Local Agent
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r local_agent/requirements.txt
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
```

Start the Windows Local Agent (Terminal 1):
```powershell
.\.venv\Scripts\python.exe -m uvicorn local_agent.main:app --host 127.0.0.1 --port 8765
```

Start the FastAPI Backend (Terminal 2):
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 3. Frontend (Terminal 3)
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173` and sign in using `BOOTSTRAP_ADMIN_USERNAME` and `BOOTSTRAP_ADMIN_PASSWORD` from `.env`.

## Docker Compose

Development stack (PostgreSQL 16, Redis, ChromaDB, FastAPI, Celery Worker/Beat, Vite frontend):
```powershell
docker compose up -d --build
docker compose exec backend alembic -c backend/alembic.ini upgrade head
```

Production stack (Gunicorn + Uvicorn workers, Nginx reverse proxy on port 80):
```powershell
docker compose -f docker-compose.prod.yml up -d --build
```

Automated Windows deployment script:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy_windows.ps1
```

## Tests & Checks

Backend tests (`pytest`):
```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

Frontend typecheck, unit tests, and build:
```powershell
cd frontend
npx.cmd tsc --noEmit
npm.cmd test
npm.cmd run build
```

End-to-end smoke check:
```powershell
.\.venv\Scripts\python.exe scripts/smoke_test.py
```

## Documentation
- [System Architecture & Security Model](docs/ARCHITECTURE.md)
- [OAuth Integrations & Ollama Local Model Guide](docs/OAUTH_AND_OLLAMA_SETUP.md)
