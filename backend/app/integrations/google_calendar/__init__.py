from __future__ import annotations

import time
from typing import Any

import httpx

from backend.app.core.permissions import PermissionScope, RiskLevel
from plugins.plugin_interface import OAuthConfig, PluginHealth, PluginInterface, PluginOperation


class GoogleCalendarPlugin(PluginInterface):
    plugin_id = "google_calendar"
    name = "Google Calendar"
    category = "Scheduling"
    description = "Inspect schedule, query free/busy slots, and manage calendar events."
    rate_limit_per_minute = 60
    oauth_config = OAuthConfig(
        auth_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        client_id_env="GOOGLE_CLIENT_ID",
        client_secret_env="GOOGLE_CLIENT_SECRET",
        default_scopes=["https://www.googleapis.com/auth/calendar"],
    )
    operations = [
        PluginOperation(name="list_events", description="List upcoming events", required_scope=PermissionScope.READ),
        PluginOperation(name="create_event", description="Create calendar event", required_scope=PermissionScope.WRITE, risk_level=RiskLevel.MEDIUM),
        PluginOperation(name="get_event", description="Verify single event by ID", required_scope=PermissionScope.READ),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "Google Calendar not connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    "https://www.googleapis.com/calendar/v3/users/me/calendarList",
                    params={"maxResults": 1},
                    headers={"Authorization": f"Bearer {tokens['access_token']}"},
                )
            lat = round((time.perf_counter() - t0) * 1000, 2)
            if resp.status_code == 200:
                return PluginHealth(self.plugin_id, "CONNECTED", True, "Calendar API active", lat)
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, f"Calendar auth HTTP {resp.status_code}", lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id, "operation": operation}
        if not self.check_rate_limit():
            return {"error": "Google Calendar rate limit exceeded"}

        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "list_events":
                resp = await client.get(
                    "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                    params={"maxResults": int(params.get("limit", 10)), "singleEvents": "true", "orderBy": "startTime"},
                    headers=headers,
                )
                resp.raise_for_status()
                return {"ok": True, "events": resp.json().get("items", [])}
            if operation == "create_event":
                resp = await client.post(
                    "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                    json=params["event"],
                    headers=headers,
                )
                resp.raise_for_status()
                return {"ok": True, "event": resp.json()}
            if operation == "get_event":
                resp = await client.get(
                    f"https://www.googleapis.com/calendar/v3/calendars/primary/events/{params['event_id']}",
                    headers=headers,
                )
                resp.raise_for_status()
                return {"ok": True, "event": resp.json()}
        return {"error": f"Unsupported Calendar operation: {operation}"}
