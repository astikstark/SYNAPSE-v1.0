from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.orchestrator import orchestrator
from backend.app.api.middleware.auth import AuthenticatedUser, get_current_user
from backend.app.core.event_bus import event_bus
from backend.app.core.permissions import permission_engine
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_db

router = APIRouter(tags=["security_approvals"])


class ApprovalDecisionRequest(BaseModel):
    note: str | None = None


class HaltRequest(BaseModel):
    reason: str = "Operator triggered global emergency HALT ALL EXECUTION"


@router.get("/api/approvals")
async def list_approvals(
    status_filter: str | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    items = await repo.list_approvals(status=status_filter)
    return {
        "approvals": [
            {
                "id": a.id,
                "task_id": a.task_id,
                "agent_id": a.agent_id,
                "action_type": a.action_type,
                "tool_name": a.tool_name,
                "risk_level": a.risk_level,
                "description": a.description,
                "payload": a.payload,
                "status": a.status,
                "decision_by": a.decision_by,
                "decision_note": a.decision_note,
                "created_at": a.created_at.isoformat(),
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            }
            for a in items
        ]
    }


@router.post("/api/approvals/{approval_id}/approve")
async def approve_request(
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    req = await repo.get_approval(approval_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if req.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Approval request already {req.status}")

    updated = await repo.decide_approval(
        approval_id=approval_id,
        status="APPROVED",
        actor=current_user.username,
        note=payload.note if payload else None,
    )
    await repo.record_audit(
        actor=current_user.username,
        action=f"approval_granted:{req.tool_name}",
        resource=approval_id,
        scope_used="ADMIN",
        risk_level=req.risk_level,
        outcome="APPROVED",
    )
    await event_bus.publish(
        channel="events",
        event_type="approval_decided",
        source=current_user.username,
        message=f"Approved {req.tool_name} ({approval_id[:8]})",
        payload={"approval_id": approval_id, "status": "APPROVED"},
    )

    resumed: dict[str, Any] | None = None
    if req.task_id:
        try:
            resumed = await orchestrator.resume_task(req.task_id, approved=True, actor=current_user.username, session=session)
        except Exception as exc:
            resumed = {"task_id": req.task_id, "resume_error": str(exc)}

    return {
        "ok": True,
        "approval_id": approval_id,
        "status": updated.status if updated else "APPROVED",
        "resumed_task": resumed,
    }


@router.post("/api/approvals/{approval_id}/reject")
async def reject_request(
    approval_id: str,
    payload: ApprovalDecisionRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    req = await repo.get_approval(approval_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if req.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Approval request already {req.status}")

    updated = await repo.decide_approval(
        approval_id=approval_id,
        status="REJECTED",
        actor=current_user.username,
        note=payload.note if payload else None,
    )
    await repo.record_audit(
        actor=current_user.username,
        action=f"approval_rejected:{req.tool_name}",
        resource=approval_id,
        scope_used="ADMIN",
        risk_level=req.risk_level,
        outcome="REJECTED",
    )
    await event_bus.publish(
        channel="events",
        event_type="approval_decided",
        source=current_user.username,
        message=f"Rejected {req.tool_name} ({approval_id[:8]})",
        payload={"approval_id": approval_id, "status": "REJECTED"},
        severity="WARNING",
    )

    resumed: dict[str, Any] | None = None
    if req.task_id:
        try:
            resumed = await orchestrator.resume_task(req.task_id, approved=False, actor=current_user.username, session=session)
        except Exception as exc:
            resumed = {"task_id": req.task_id, "resume_error": str(exc)}

    return {
        "ok": True,
        "approval_id": approval_id,
        "status": updated.status if updated else "REJECTED",
        "resumed_task": resumed,
    }


@router.post("/api/security/halt")
async def halt_all_execution(
    payload: HaltRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    reason = payload.reason if payload else "Operator emergency HALT ALL EXECUTION"
    return await orchestrator.halt_all_execution(actor=current_user.username, reason=reason, session=session)


@router.post("/api/security/resume")
async def resume_from_halt(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if "ADMIN" not in current_user.scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ADMIN scope required to lift lockdown")
    permission_engine.clear_halt()
    repo = SynapseRepository(session)
    await repo.record_audit(
        actor=current_user.username,
        action="RESUME_FROM_HALT",
        resource="global_orchestrator",
        scope_used="ADMIN",
        risk_level="HIGH",
        outcome="OPERATIONAL",
    )
    await event_bus.publish("system", "security_resumed", current_user.username, "Security lockdown cleared by operator")
    return {"halted": False, "cleared_by": current_user.username}


@router.get("/api/security/overview")
async def security_overview(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    creds = await repo.list_credentials(current_user.id)
    sessions = await repo.list_active_sessions(current_user.id)
    approvals = await repo.list_approvals(limit=50)
    audits = await repo.list_audit_trails(limit=80)
    alerts = await repo.list_audit_trails(limit=40, security_alerts_only=True)

    return {
        "halt_status": permission_engine.halt_status,
        "connected_accounts": [
            {"provider": c.provider, "status": c.status, "scopes": c.scopes, "account_label": c.account_label}
            for c in creds
        ],
        "active_sessions": [
            {"id": s.id, "jti": s.jti[:12] + "...", "expires_at": s.expires_at.isoformat()}
            for s in sessions
        ],
        "pending_approvals": [
            {
                "id": a.id,
                "agent_id": a.agent_id,
                "tool_name": a.tool_name,
                "risk_level": a.risk_level,
                "description": a.description,
                "created_at": a.created_at.isoformat(),
            }
            for a in approvals
            if a.status == "PENDING"
        ],
        "security_alerts": [
            {
                "id": al.id,
                "actor": al.actor,
                "action": al.action,
                "risk_level": al.risk_level,
                "outcome": al.outcome,
                "details": al.details,
                "created_at": al.created_at.isoformat(),
            }
            for al in alerts
        ],
        "recent_audits": [
            {
                "id": a.id,
                "actor": a.actor,
                "action": a.action,
                "scope_used": a.scope_used,
                "risk_level": a.risk_level,
                "outcome": a.outcome,
                "created_at": a.created_at.isoformat(),
            }
            for a in audits
        ],
    }
