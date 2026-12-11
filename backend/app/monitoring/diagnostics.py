from __future__ import annotations

import socket
from typing import Any

import httpx
from sqlalchemy import text

from backend.app.core.config import get_settings
from backend.app.core.permissions import permission_engine
from backend.app.database.session import get_session_factory
from backend.app.monitoring.metrics import fetch_live_system_metrics


async def check_internet_connectivity() -> bool:
    """Non-blocking socket probe to verify outbound connectivity."""
    try:
        sock = socket.create_connection(("1.1.1.1", 53), timeout=1.0)
        sock.close()
        return True
    except OSError:
        return False


async def check_ollama_health() -> dict[str, Any]:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            resp = await client.get(f"{settings.ollama_base_url}/api/tags")
            if resp.status_code == 200:
                models = [m.get("name") for m in resp.json().get("models", []) if m.get("name")]
                return {"available": True, "url": settings.ollama_base_url, "models": models}
    except Exception as exc:
        return {"available": False, "url": settings.ollama_base_url, "models": [], "error": str(exc)}
    return {"available": False, "url": settings.ollama_base_url, "models": []}


async def check_redis_health() -> dict[str, Any]:
    settings = get_settings()
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.redis_url, socket_connect_timeout=0.6, socket_timeout=0.6)
        pong = await client.ping()
        await client.aclose()
        return {"available": bool(pong), "url": settings.redis_url}
    except Exception as exc:
        return {"available": False, "url": settings.redis_url, "error": str(exc)}


async def check_database_health() -> dict[str, Any]:
    try:
        factory = get_session_factory()
        async with factory() as session:
            await session.execute(text("SELECT 1"))
        return {"available": True}
    except Exception as exc:
        return {"available": False, "error": str(exc)}


async def run_full_diagnostics() -> dict[str, Any]:
    settings = get_settings()
    db_status = await check_database_health()
    redis_status = await check_redis_health()
    ollama_status = await check_ollama_health()
    sys_metrics = await fetch_live_system_metrics()
    internet_ok = await check_internet_connectivity()

    cloud_providers = {
        "gemini": bool(settings.gemini_api_key),
        "openai": bool(settings.openai_api_key),
        "anthropic": bool(settings.anthropic_api_key),
    }

    if permission_engine.is_halted:
        overall_status = "SECURITY LOCKDOWN"
    elif not db_status["available"]:
        overall_status = "ERROR"
    elif not sys_metrics.get("local_agent_online") or (not ollama_status["available"] and not any(cloud_providers.values())):
        overall_status = "DEGRADED"
    else:
        overall_status = "OPERATIONAL"

    return {
        "status": overall_status,
        "version": settings.app_version,
        "operating_mode": settings.synapse_operating_mode,
        "workspace": settings.synapse_workspace_name,
        "internet_online": internet_ok,
        "database": db_status,
        "redis": redis_status,
        "ollama": ollama_status,
        "cloud_providers": cloud_providers,
        "local_agent_online": sys_metrics.get("local_agent_online", False),
        "security_halt": permission_engine.halt_status,
        "metrics": sys_metrics,
    }
