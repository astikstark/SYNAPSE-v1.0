from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.middleware.auth import AuthenticatedUser, get_current_user
from backend.app.core.config import get_settings
from backend.app.core.event_bus import event_bus
from backend.app.core.security import token_service, verify_password
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


async def _issue_user_session(user: Any, repo: SynapseRepository, action: str) -> dict[str, object]:
    token, jti, expires_at = token_service.create_access_token(
        subject=user.id,
        username=user.username,
        role=user.role,
        scopes=list(user.scopes),
    )
    await repo.create_session(user.id, jti, expires_at)
    await repo.record_audit(actor=user.username, action=action, resource="session", outcome="SUCCESS")
    await event_bus.publish("events", action, user.username, f"Operator '{user.username}' authenticated")

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat(),
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "scopes": user.scopes,
        },
    }


@router.post("/login")
async def login(payload: LoginRequest, session: AsyncSession = Depends(get_db)) -> dict[str, object]:
    repo = SynapseRepository(session)
    user = await repo.get_user_by_username(payload.username)
    if not user or not verify_password(payload.password, user.hashed_password):
        await repo.record_audit(
            actor=payload.username,
            action="auth_login",
            resource="session",
            outcome="FAILED",
            risk_level="MEDIUM",
            is_security_alert=True,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    return await _issue_user_session(user, repo, "auth_login")


@router.post("/local-hud")
async def local_hud_auto_auth(request: Request, session: AsyncSession = Depends(get_db)) -> dict[str, object]:
    """Issue an authenticated JWT for the local operator when opened on localhost in non-production."""
    settings = get_settings()
    if settings.synapse_env == "production" or not settings.hud_auto_auth:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Local HUD auto-auth is disabled")

    client_host = request.client.host if request.client else ""
    if client_host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Local HUD auto-auth restricted to loopback")

    repo = SynapseRepository(session)
    user = await repo.ensure_bootstrap_user(
        username=settings.bootstrap_admin_username,
        email=settings.bootstrap_admin_email,
        password=settings.bootstrap_admin_password,
    )
    return await _issue_user_session(user, repo, "auth_local_hud")


@router.post("/logout")
async def logout(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    token_service.revoke_jti(current_user.jti)
    repo = SynapseRepository(session)
    await repo.revoke_session(current_user.jti)
    await repo.record_audit(actor=current_user.username, action="auth_logout", resource="session", outcome="SUCCESS")
    return {"ok": True, "revoked": True}


@router.get("/session")
async def get_session_info(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    repo = SynapseRepository(session)
    active_sessions = await repo.list_active_sessions(current_user.id)
    return {
        "authenticated": True,
        "user": {
            "id": current_user.id,
            "username": current_user.username,
            "email": current_user.email,
            "role": current_user.role,
            "scopes": current_user.scopes,
        },
        "active_sessions": len(active_sessions),
    }
