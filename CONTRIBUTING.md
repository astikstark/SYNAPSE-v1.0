# Contributing to SYNAPSE v1.0

Thank you for contributing to SYNAPSE! Please review [ARCHITECTURE.md](docs/ARCHITECTURE.md) and the guidelines below before submitting a pull request.

## Local Development Setup

1. Copy `.env.example` to `.env` (never commit `.env` or real secrets):
   ```powershell
   Copy-Item .env.example .env
   ```
2. Install backend and local agent dependencies in a virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r local_agent/requirements.txt
   ```
3. Install frontend dependencies:
   ```bash
   cd frontend
   npm ci
   ```

## Verification Checks

Run both backend and frontend suites before pushing:

```bash
# Backend tests
pytest -v

# Frontend typecheck, unit tests, and production build
cd frontend
npm run typecheck
npm test
npm run build
```

## Security & Architecture Guardrails

- Keep approval-gated execution intact: high-risk actions and local commands must continue flowing through `PermissionEngine` and `command_runner` risk tiers.
- Keep `finance_agent` strictly read-only unless explicitly authorized through policy tests.
- Untrusted external payloads (email, calendar, web snippets) must remain isolated via `prompt_guard`.
