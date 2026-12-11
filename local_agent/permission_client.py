from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import Header, HTTPException, status


def get_expected_agent_token() -> str:
    return os.getenv("LOCAL_AGENT_TOKEN") or os.getenv("SYNAPSE_EPHEMERAL_AGENT_TOKEN", "")


def verify_agent_token(x_synapse_agent_token: str | None = Header(default=None)) -> None:
    expected = get_expected_agent_token()
    if expected and x_synapse_agent_token != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid X-Synapse-Agent-Token")


async def check_backend_approval(approval_id: str, backend_url: str, jwt_token: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(
                f"{backend_url}/api/approvals",
                headers={"Authorization": f"Bearer {jwt_token}"},
            )
            if resp.status_code == 200:
                for item in resp.json().get("approvals", []):
                    if item.get("id") == approval_id and item.get("status") == "APPROVED":
                        return True
    except Exception:
        pass
    return False


def validate_operation_permission(risk_tier: str, approved: bool) -> dict[str, Any]:
    if risk_tier.upper() in {"HIGH", "CRITICAL"} and not approved:
        return {"allowed": False, "reason": "Explicit human approval mandatory for HIGH/CRITICAL local operations"}
    return {"allowed": True, "reason": "Permitted"}
