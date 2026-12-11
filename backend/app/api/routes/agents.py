from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.orchestrator import AGENTS, orchestrator
from backend.app.api.middleware.auth import AuthenticatedUser, get_current_user
from backend.app.core.permissions import PermissionScope, permission_engine
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_db

router = APIRouter(prefix="/api/agents", tags=["agents"])


class UpdateAgentPermissionsRequest(BaseModel):
    allowed_scopes: list[str]
    read_only: bool | None = None


@router.get("")
async def list_agents(current_user: AuthenticatedUser = Depends(get_current_user)) -> dict[str, Any]:
    orchestrator.ensure_bootstrapped()
    return {
        "agents": [agent.to_status_dict() for agent in AGENTS.values()],
        "halt_status": permission_engine.halt_status,
    }


@router.post("/{agent_id}/start")
async def start_agent(
    agent_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    agent = AGENTS.get(agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent '{agent_id}' not found")
    if permission_engine.is_halted:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail="Global HALT ALL EXECUTION is active")
    await agent.set_state("IDLE", None, session=session)
    return {"ok": True, "agent": agent.to_status_dict()}


@router.post("/{agent_id}/pause")
async def pause_agent(
    agent_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    agent = AGENTS.get(agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent '{agent_id}' not found")
    await agent.set_state("PAUSED", "Paused by operator", session=session)
    return {"ok": True, "agent": agent.to_status_dict()}


@router.post("/{agent_id}/stop")
async def stop_agent(
    agent_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    agent = AGENTS.get(agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent '{agent_id}' not found")
    await agent.set_state("STOPPED", "Stopped by operator", session=session)
    return {"ok": True, "agent": agent.to_status_dict()}


@router.put("/{agent_id}/permissions")
async def update_agent_permissions(
    agent_id: str,
    payload: UpdateAgentPermissionsRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if "ADMIN" not in current_user.scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ADMIN scope required to alter agent permissions")
    agent = AGENTS.get(agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent '{agent_id}' not found")

    scopes = {PermissionScope(s.upper()) for s in payload.allowed_scopes}
    boundary = permission_engine.update_agent_scopes(agent_id, scopes, read_only=payload.read_only)
    agent.allowed_scopes = set(boundary.allowed_scopes)
    agent.read_only = boundary.read_only
    await agent.set_state(agent.status, agent.current_objective, session=session)
    repo = SynapseRepository(session)
    await repo.record_audit(
        actor=current_user.username,
        action="update_agent_permissions",
        resource=agent_id,
        scope_used="ADMIN",
        risk_level="MEDIUM",
        details={"allowed_scopes": [s.value for s in boundary.allowed_scopes], "read_only": boundary.read_only},
    )
    return {"ok": True, "agent": agent.to_status_dict()}
