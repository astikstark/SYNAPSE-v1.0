from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.agents.orchestrator import AGENTS, orchestrator
from backend.app.api.middleware.auth import LatencyMetricsMiddleware
from backend.app.api.routes import agents, assistant, auth, automations, integrations, memory, security, system, ws
from backend.app.core.config import get_settings
from backend.app.core.event_bus import event_bus
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_session_factory, init_db
from backend.app.monitoring.logging import configure_logging

_runtime_init_lock = asyncio.Lock()
_runtime_initialized = False


async def ensure_runtime_initialized() -> None:
    """Idempotent runtime initialization supporting both ASGI lifespan and serverless cold starts."""
    global _runtime_initialized
    if _runtime_initialized:
        return
    async with _runtime_init_lock:
        if _runtime_initialized:
            return
        settings = get_settings()
        configure_logging("INFO")
        await init_db()
        orchestrator.ensure_bootstrapped()
        if not settings.redis_url.startswith(("redis://localhost", "redis://127.0.0.1")):
            event_bus.configure_redis(settings.redis_url)

        factory = get_session_factory()
        async with factory() as session:
            repo = SynapseRepository(session)
            await repo.ensure_bootstrap_user(
                username=settings.bootstrap_admin_username,
                email=settings.bootstrap_admin_email,
                password=settings.bootstrap_admin_password,
            )
            for agent in AGENTS.values():
                await agent.set_state("IDLE", None, session=session)

        await event_bus.publish(
            channel="system",
            event_type="system_boot",
            source="synapse_core",
            message=f"SYNAPSE v{settings.app_version} initialized in {settings.synapse_operating_mode} mode",
        )
        _runtime_initialized = True


@asynccontextmanager
async def lifespan(app: FastAPI) -> Any:
    await ensure_runtime_initialized()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="SYNAPSE v1.0 Intelligence Platform",
        description="One Intelligence. Infinite Connections.",
        version=settings.app_version,
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def ensure_bootstrapped_middleware(request: Request, call_next: Any) -> Any:
        await ensure_runtime_initialized()
        return await call_next(request)

    application.add_middleware(LatencyMetricsMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth.router)
    application.include_router(integrations.router)
    application.include_router(assistant.router)
    application.include_router(agents.router)
    application.include_router(automations.router)
    application.include_router(memory.router)
    application.include_router(system.router)
    application.include_router(security.router)
    application.include_router(ws.router)

    @application.get("/api/info")
    async def api_info() -> dict[str, str]:
        return {"name": "SYNAPSE v1.0", "motto": "One Intelligence. Infinite Connections.", "docs": "/docs"}

    dist_dir = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @application.get("/", response_model=None)
    async def serve_root() -> Any:
        index_file = dist_dir / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        return {"name": "SYNAPSE v1.0", "motto": "One Intelligence. Infinite Connections.", "docs": "/docs"}

    @application.get("/{full_path:path}", response_model=None)
    async def serve_spa_fallback(full_path: str) -> Any:
        if full_path.startswith(("api/", "ws/", "docs", "openapi.json", "redoc")):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (dist_dir / full_path).resolve()
        if dist_dir.exists() and candidate.is_file() and str(candidate).startswith(str(dist_dir.resolve())):
            return FileResponse(candidate)
        index_file = dist_dir / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Frontend bundle not built")

    return application


app = create_app()
