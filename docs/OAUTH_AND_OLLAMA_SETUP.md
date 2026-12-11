# OAuth Integrations & Local Ollama Setup

## Local Ollama Models
SYNAPSE automatically probes `OLLAMA_BASE_URL` (default `http://localhost:11434`).
1. Install Ollama for Windows and pull a model:
   ```powershell
   ollama pull qwen2.5:3b
   ```
2. Verify it appears via `ollama list` and inside the Top System Bar AI popover (`qwen2.5:3b`).
3. In `HYBRID` mode, privacy-sensitive tasks (local files, memory, finance) automatically route to local Ollama when available.

## Application Matrix OAuth Configuration
Configure optional OAuth client IDs and secrets in `.env`:
- **Google (Gmail, Calendar, Drive)**: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`
- **GitHub**: `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`
- **Notion**: `NOTION_CLIENT_ID`, `NOTION_CLIENT_SECRET`
- **Slack**: `SLACK_CLIENT_ID`, `SLACK_CLIENT_SECRET`
- **Discord**: `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`
- **Spotify**: `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`
- **Microsoft (Outlook, OneDrive)**: `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_TENANT_ID`

All tokens connected through `POST /api/integrations/connect` or Application Matrix UI are encrypted with Fernet before storage in `oauth_credentials`.

## Troubleshooting
- **502 / Backend unreachable in HUD**: Confirm FastAPI is running on port `8000` and `/api/system/health` returns HTTP `200`.
- **`local_agent` shows OFFLINE**: Start `uvicorn local_agent.main:app --host 127.0.0.1 --port 8765` with matching `LOCAL_AGENT_TOKEN`.
- **Database migrations**: Run `alembic -c backend/alembic.ini upgrade head` after changing `DATABASE_URL`.
