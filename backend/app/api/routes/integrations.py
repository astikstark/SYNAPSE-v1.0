from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.middleware.auth import AuthenticatedUser, get_current_user
from backend.app.core.event_bus import event_bus
from backend.app.core.security import CredentialVault
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_db
from plugins.registry import plugin_registry

router = APIRouter(prefix="/api/integrations", tags=["integrations"])


class ConnectIntegrationRequest(BaseModel):
    provider: str
    access_token: str = Field(..., min_length=4)
    refresh_token: str | None = None
    account_label: str | None = None
    scopes: list[str] = Field(default_factory=list)


@router.get("")
async def list_integrations(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    creds = {c.provider: c for c in await repo.list_credentials(current_user.id)}
    vault = CredentialVault()

    items: list[dict[str, Any]] = []
    for plugin in plugin_registry.list_plugins():
        cred = creds.get(plugin.plugin_id)
        tokens: dict[str, Any] | None = None
        if cred and cred.encrypted_tokens:
            try:
                tokens = vault.decrypt_json(cred.encrypted_tokens)
            except Exception:
                tokens = None

        health = await plugin.health_check(tokens)
        meta = plugin.metadata_dict()
        items.append(
            {
                **meta,
                "status": cred.status if cred and tokens else health.status,
                "health_message": health.message,
                "latency_ms": health.latency_ms,
                "granted_scopes": cred.scopes if cred else [],
                "account_label": cred.account_label if cred else None,
                "last_sync_at": cred.last_sync_at.isoformat() if cred and cred.last_sync_at else None,
                "operation_count": cred.operation_count if cred else 0,
            }
        )
    return {"integrations": items, "count": len(items)}


@router.post("/connect")
async def connect_integration(
    payload: ConnectIntegrationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    plugin = plugin_registry.get(payload.provider)
    if not plugin:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown integration provider '{payload.provider}'")

    vault = CredentialVault()
    token_bundle = {"access_token": payload.access_token, "refresh_token": payload.refresh_token}
    encrypted = vault.encrypt_json(token_bundle)
    scopes = payload.scopes or plugin.oauth_config.default_scopes

    repo = SynapseRepository(session)
    cred = await repo.upsert_credential(
        user_id=current_user.id,
        provider=payload.provider,
        status="CONNECTED",
        encrypted_tokens=encrypted,
        scopes=scopes,
        account_label=payload.account_label or current_user.email,
    )
    await repo.record_audit(
        actor=current_user.username,
        action="integration_connect",
        resource=payload.provider,
        scope_used="WRITE",
        risk_level="MEDIUM",
        outcome="SUCCESS",
    )
    await event_bus.publish("events", "integration_connected", current_user.username, f"Connected {plugin.name}")
    return {
        "ok": True,
        "provider": cred.provider,
        "status": cred.status,
        "scopes": cred.scopes,
        "account_label": cred.account_label,
    }


@router.delete("/{provider}")
async def disconnect_integration(
    provider: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    deleted = await repo.delete_credential(current_user.id, provider)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"No credential stored for '{provider}'")
    await repo.record_audit(actor=current_user.username, action="integration_disconnect", resource=provider, scope_used="WRITE", outcome="SUCCESS")
    await event_bus.publish("events", "integration_disconnected", current_user.username, f"Disconnected {provider}")
    return {"ok": True, "provider": provider, "status": "DISCONNECTED"}


@router.get("/{provider}/status")
async def integration_status(
    provider: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    plugin = plugin_registry.get(provider)
    if not plugin:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown integration '{provider}'")
    repo = SynapseRepository(session)
    cred = await repo.get_credential(current_user.id, provider)
    tokens = None
    if cred and cred.encrypted_tokens:
        try:
            tokens = CredentialVault().decrypt_json(cred.encrypted_tokens)
        except Exception:
            tokens = None
    health = await plugin.health_check(tokens)
    return {
        "provider": provider,
        "status": health.status,
        "configured": health.configured,
        "message": health.message,
        "latency_ms": health.latency_ms,
        "stored_credential": bool(cred),
    }
