from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware

from backend.app.core.security import token_service
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_db
from backend.app.monitoring.metrics import metrics_tracker

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthenticatedUser:
    id: str
    username: str
    email: str
    role: str
    scopes: list[str]
    jti: str


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db),
) -> AuthenticatedUser:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token")
    try:
        payload = token_service.decode_token(credentials.credentials)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid or expired token: {exc}") from exc

    repo = SynapseRepository(session)
    user = await repo.get_user_by_id(str(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or unknown user")

    # Verify DB session not revoked
    sessions = await repo.list_active_sessions(user.id)
    if not any(s.jti == payload["jti"] for s in sessions):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been revoked")

    return AuthenticatedUser(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        scopes=list(user.scopes or payload.get("scopes", [])),
        jti=str(payload["jti"]),
    )


class LatencyMetricsMiddleware(BaseHTTPMiddleware):
    """Records live HTTP API response latencies into MetricsTracker."""

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if request.url.path.startswith("/api/"):
            metrics_tracker.record_api_latency(elapsed_ms)
        response.headers["X-Synapse-Latency-Ms"] = f"{elapsed_ms:.2f}"
        return response
