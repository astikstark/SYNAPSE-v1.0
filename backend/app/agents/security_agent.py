from __future__ import annotations

from typing import Any

from backend.app.agents.base import BaseSynapseAgent
from backend.app.core.permissions import PermissionScope, RiskLevel, permission_engine
from backend.app.core.security import prompt_guard
from backend.app.execution.tool_registry import ToolSpec, tool_registry


async def _audit_status(params: dict[str, Any]) -> dict[str, Any]:
    raw_text = str(params.get("raw_objective") or params.get("objective") or "")
    scan = prompt_guard.inspect_and_isolate(raw_text, source="user_or_external")
    return {
        "ok": True,
        "halt_status": permission_engine.halt_status,
        "injection_risk_score": scan.risk_score,
        "detected_patterns": scan.detected_patterns,
        "is_suspicious": scan.is_suspicious,
    }


class SecurityAgent(BaseSynapseAgent):
    agent_id = "security_agent"
    name = "SECURITY AGENT"
    role = "Zero-trust policy enforcement, prompt-injection detection, and audit inspection"
    assigned_tools = ["security.audit_status"]
    allowed_scopes = {PermissionScope.READ, PermissionScope.ADMIN}
    read_only = False


def register_security_tools() -> None:
    tool_registry.register(
        ToolSpec(
            name="security.audit_status",
            description="Evaluate zero-trust security posture and prompt injection signatures",
            agent_id="security_agent",
            required_scope=PermissionScope.READ,
            risk_level=RiskLevel.LOW,
            action_type="security_audit",
            handler=_audit_status,
        )
    )


security_agent = SecurityAgent()
