from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.middleware.auth import AuthenticatedUser, get_current_user
from backend.app.core.config import get_settings
from backend.app.core.event_bus import event_bus
from backend.app.database.models import TelemetrySnapshot
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_db
from backend.app.monitoring.diagnostics import run_full_diagnostics
from backend.app.monitoring.metrics import fetch_live_system_metrics, metrics_tracker

router = APIRouter(prefix="/api/system", tags=["system"])


class LocalFileSearchRequest(BaseModel):
    query: str = ""
    directory: str | None = None
    limit: int = 30


@router.get("/health")
async def system_health() -> dict[str, Any]:
    """Real health check across database, Redis, Ollama, cloud AI, and Windows local_agent."""
    return await run_full_diagnostics()


@router.get("/metrics")
async def system_metrics(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    live = await fetch_live_system_metrics()
    repo = SynapseRepository(session)
    snap = await repo.record_telemetry(
        TelemetrySnapshot(
            source="local_agent" if live.get("local_agent_online") else "backend_psutil",
            cpu_percent=float(live.get("cpu_percent", 0.0)),
            gpu_percent=float(live.get("gpu_percent", 0.0)),
            vram_percent=float(live.get("vram_percent", 0.0)),
            ram_percent=float(live.get("ram_percent", 0.0)),
            disk_percent=float(live.get("disk_percent", 0.0)),
            network_sent_mbps=float(live.get("network_sent_mbps", 0.0)),
            network_recv_mbps=float(live.get("network_recv_mbps", 0.0)),
            api_latency_ms=float(live.get("api_latency_ms", 0.0)),
            active_model=str(live.get("active_model", "")),
            raw_payload=live,
        )
    )
    history = await repo.list_telemetry(limit=30)
    return {
        "current": live,
        "snapshot_id": snap.id,
        "history": [
            {
                "timestamp": h.created_at.isoformat(),
                "cpu_percent": h.cpu_percent,
                "gpu_percent": h.gpu_percent,
                "vram_percent": h.vram_percent,
                "ram_percent": h.ram_percent,
                "disk_percent": h.disk_percent,
                "network_sent_mbps": h.network_sent_mbps,
                "network_recv_mbps": h.network_recv_mbps,
                "api_latency_ms": h.api_latency_ms,
            }
            for h in history
        ],
    }


@router.get("/activity")
async def system_activity(
    limit: int = 80,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    audits = await repo.list_audit_trails(limit=limit)
    return {
        "events": event_bus.recent_events(limit=limit),
        "audit_trail": [
            {
                "id": a.id,
                "actor": a.actor,
                "action": a.action,
                "resource": a.resource,
                "scope_used": a.scope_used,
                "risk_level": a.risk_level,
                "outcome": a.outcome,
                "is_security_alert": a.is_security_alert,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
    }


@router.post("/agent-telemetry")
async def ingest_local_agent_telemetry(
    payload: dict[str, Any],
    x_synapse_agent_token: str | None = Header(default=None),
) -> dict[str, bool]:
    settings = get_settings()
    if x_synapse_agent_token != settings.local_agent_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid local agent token")
    metrics_tracker.update_local_telemetry(payload)
    await event_bus.publish("system", "telemetry_update", "local_agent", "System metrics updated", payload=payload)
    return {"ok": True}


@router.post("/files/search")
async def proxy_local_file_search(
    payload: LocalFileSearchRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{settings.local_agent_url}/files/search",
                json=payload.model_dump(),
                headers={"X-Synapse-Agent-Token": settings.local_agent_token},
            )
            if resp.status_code == 200:
                return resp.json()
            return {"files": [], "local_agent_online": True, "error": resp.text}
    except Exception as exc:
        return {"files": [], "local_agent_online": False, "error": f"Windows local_agent offline: {exc}"}
