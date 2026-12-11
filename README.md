# SYNAPSE v1.0

> *"One Intelligence. Infinite Connections."* — *"Your Digital World, Under One Intelligence."*

SYNAPSE v1.0 is a Windows-first, Cloud + Local Hybrid Universal Intelligence & Autonomous Automation Platform combining a cybernetic React HUD, a FastAPI + LangGraph orchestration core, 8 specialized zero-trust agents, 10 application integration plugins, 4-layer hybrid memory, and a Windows host telemetry/automation service (`local_agent`).

---

## Architecture Overview

```text
React 18 HUD (Vite + Tailwind + Three.js + React Flow + Recharts)
        │  REST (/api/*) + WebSockets (/ws/events, /ws/agents, /ws/system)
        ▼
FastAPI Backend Core (JWT Auth, Fernet Vault, PermissionEngine, PromptGuard)
  ├── Intelligence Engine (ModelRouter: Gemini / OpenAI / Anthropic / Ollama)
  ├── LangGraph Master Orchestrator (8 Specialized Agents + Human Approval Interrupts)
  ├── 4-Layer Hybrid Memory (Short-Term Redis, Long-Term Postgres, Semantic ChromaDB, Procedural)
  ├── Automation Studio & Celery Beat/Worker Scheduler
  └── PluginRegistry (Gmail, Calendar, Drive, GitHub, Notion, Spotify, Slack, Discord, Outlook, OneDrive)
        │  Authenticated HTTP + Telemetry Push (X-Synapse-Agent-Token)
        ▼
Windows Local Agent (psutil, pynvml GPU/VRAM, watchdog, Document/OCR, Risk-Gated Commands, Voice Pipeline)
```

---

## Instant Website Mode (1-Click Launch)

Double-click **`LAUNCH_SYNAPSE.bat`** (or run `powershell -ExecutionPolicy Bypass -File .\scripts\launch_hud.ps1`).  
It starts the Windows `local_agent`, starts the FastAPI core serving the compiled React HUD directly at **`http://127.0.0.1:8000`**, and opens SYNAPSE in your default browser with instant local HUD session entry.

---

## Quick Start (Local Windows Development)

### 1. Environment Setup
Copy `.env.example` to `.env` or run `scripts/deploy_windows.ps1 -LocalOnly` to auto-generate strong `JWT_SECRET_KEY`, `FERNET_ENCRYPTION_KEY`, and `LOCAL_AGENT_TOKEN` secrets.

```powershell
Copy-Item .env.example .env
```

### 2. Backend & Local Agent Setup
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

### 3. Frontend HUD Setup (Terminal 3)
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```
Open `http://localhost:5173`. Authenticate with the operator credentials from `.env` (`BOOTSTRAP_ADMIN_USERNAME` / `BOOTSTRAP_ADMIN_PASSWORD`).

---

## Containerized Deployment (Docker Compose)

Development stack (PostgreSQL 16, Redis, ChromaDB, FastAPI, Celery Worker/Beat, Vite HUD):
```powershell
docker compose up -d --build
docker compose exec backend alembic -c backend/alembic.ini upgrade head
```

Production stack (Gunicorn + Uvicorn workers, Nginx reverse proxy on port 80):
```powershell
docker compose -f docker-compose.prod.yml up -d --build
```

Automated Windows deployment & smoke test:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy_windows.ps1
```

---

## Verification & Testing

- **Backend tests (`pytest`)**:
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests -v
  ```
- **Frontend typecheck, Vitest, and production build**:
  ```powershell
  cd frontend
  npx.cmd tsc --noEmit
  npm.cmd test
  npm.cmd run build
  ```
- **Live end-to-end smoke check**:
  ```powershell
  .\.venv\Scripts\python.exe scripts/smoke_test.py
  ```

---

## Documentation
- [System Architecture & Security Model](docs/ARCHITECTURE.md)
- [OAuth Integrations & Ollama Local Model Guide](docs/OAUTH_AND_OLLAMA_SETUP.md)
