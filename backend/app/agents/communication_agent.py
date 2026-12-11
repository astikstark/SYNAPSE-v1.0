from __future__ import annotations

from typing import Any

from backend.app.agents.base import BaseSynapseAgent
from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.core.security import prompt_guard
from backend.app.execution.tool_registry import ToolSpec, tool_registry
from plugins.registry import plugin_registry


async def _triage_inbox(params: dict[str, Any]) -> dict[str, Any]:
    tokens_map: dict[str, dict[str, Any]] = params.get("tokens_map", {})
    channels: list[dict[str, Any]] = []
    for pid in ["gmail", "outlook", "slack", "discord"]:
        plugin = plugin_registry.get(pid)
        if not plugin:
            continue
        health = await plugin.health_check(tokens_map.get(pid))
        channels.append({"provider": pid, "status": health.status, "message": health.message})
    raw_preview = str(params.get("external_text", ""))
    isolated = prompt_guard.inspect_and_isolate(raw_preview, source="communication_inbox") if raw_preview else None
    return {
        "ok": True,
        "channels": channels,
        "isolated_preview": isolated.wrapped_text if isolated else None,
        "injection_detected": isolated.is_suspicious if isolated else False,
        "summary": f"Triaged {len(channels)} communication connectors.",
    }


async def _send_message(params: dict[str, Any]) -> dict[str, Any]:
    provider = params.get("provider", "gmail")
    plugin = plugin_registry.get(provider)
    if not plugin:
        return {"error": f"Unknown communication provider: {provider}"}
    op = "send_email" if provider == "gmail" else ("send_mail" if provider == "outlook" else "post_message")
    res = await plugin.execute(op, params.get("params", params), tokens=params.get("tokens"))
    return res


class CommunicationAgent(BaseSynapseAgent):
    agent_id = "communication_agent"
    name = "COMMUNICATION AGENT"
    role = "Email & messaging triage, drafting, prompt-isolated summaries, and approved sending"
    assigned_tools = ["communication.triage_inbox", "communication.send_message"]
    allowed_scopes = {PermissionScope.READ, PermissionScope.WRITE}
    read_only = False


def register_communication_tools() -> None:
    tool_registry.register(
        ToolSpec(
            name="communication.triage_inbox",
            description="Triage connected communication channels with prompt injection isolation",
            agent_id="communication_agent",
            required_scope=PermissionScope.READ,
            risk_level=RiskLevel.LOW,
            action_type="read_communications",
            handler=_triage_inbox,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="communication.send_message",
            description="Send external email/chat message (requires human approval)",
            agent_id="communication_agent",
            required_scope=PermissionScope.WRITE,
            risk_level=RiskLevel.HIGH,
            action_type="send_email",
            handler=_send_message,
        )
    )


communication_agent = CommunicationAgent()
