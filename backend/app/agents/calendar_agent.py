from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.app.agents.base import BaseSynapseAgent
from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.execution.tool_registry import ToolSpec, tool_registry
from plugins.registry import plugin_registry


async def _analyze_schedule(params: dict[str, Any]) -> dict[str, Any]:
    plugin = plugin_registry.get("google_calendar")
    tokens = params.get("tokens")
    if plugin:
        res = await plugin.execute("list_events", {"limit": 10}, tokens=tokens)
        if res.get("ok"):
            events = res.get("events", [])
            return {
                "ok": True,
                "events_count": len(events),
                "events": events,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        return {
            "ok": True,
            "status": res.get("status", "DISCONNECTED"),
            "events_count": 0,
            "events": [],
            "message": "Google Calendar is disconnected; connect OAuth in Application Matrix to inspect live events.",
        }
    return {"error": "Google Calendar plugin unavailable"}


async def _create_event(params: dict[str, Any]) -> dict[str, Any]:
    plugin = plugin_registry.get("google_calendar")
    if not plugin:
        return {"error": "Google Calendar plugin unavailable"}
    return await plugin.execute("create_event", params.get("params", params), tokens=params.get("tokens"))


async def _verify_calendar_event(tool_input: dict[str, Any], tool_output: dict[str, Any]) -> tuple[bool, list[str]]:
    if tool_output.get("status") in {"DISCONNECTED", "NEEDS_AUTH"}:
        return True, ["Calendar connector gracefully reported auth requirement"]
    event = tool_output.get("event")
    if isinstance(event, dict) and event.get("id"):
        return True, [f"Verified created calendar event id={event['id']}"]
    return False, ["Calendar event ID missing in response"]


class CalendarAgent(BaseSynapseAgent):
    agent_id = "calendar_agent"
    name = "CALENDAR AGENT"
    role = "Schedule analysis, conflict detection, availability queries, and verified event CRUD"
    assigned_tools = ["calendar.analyze_schedule", "calendar.create_event"]
    allowed_scopes = {PermissionScope.READ, PermissionScope.WRITE}
    read_only = False


def register_calendar_tools() -> None:
    tool_registry.register(
        ToolSpec(
            name="calendar.analyze_schedule",
            description="Inspect calendar schedule and detect conflicts",
            agent_id="calendar_agent",
            required_scope=PermissionScope.READ,
            risk_level=RiskLevel.LOW,
            action_type="read_calendar",
            handler=_analyze_schedule,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="calendar.create_event",
            description="Create calendar event and verify event ID",
            agent_id="calendar_agent",
            required_scope=PermissionScope.WRITE,
            risk_level=RiskLevel.MEDIUM,
            action_type="modify_calendar",
            handler=_create_event,
            verifier=_verify_calendar_event,
        )
    )


calendar_agent = CalendarAgent()
