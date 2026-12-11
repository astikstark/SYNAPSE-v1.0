from __future__ import annotations

import time
from typing import Any

import httpx

from backend.app.core.permissions import PermissionScope, RiskLevel
from plugins.plugin_interface import OAuthConfig, PluginHealth, PluginInterface, PluginOperation


class SlackPlugin(PluginInterface):
    plugin_id = "slack"
    name = "Slack"
    category = "Communication"
    description = "Search Slack messages, read channels, and send approved messages."
    rate_limit_per_minute = 50
    oauth_config = OAuthConfig(
        auth_url="https://slack.com/oauth/v2/authorize",
        token_url="https://slack.com/api/oauth.v2.access",
        client_id_env="SLACK_CLIENT_ID",
        client_secret_env="SLACK_CLIENT_SECRET",
        default_scopes=["channels:read", "channels:history", "chat:write"],
    )
    operations = [
        PluginOperation(name="list_channels", description="List Slack channels", required_scope=PermissionScope.READ),
        PluginOperation(name="post_message", description="Send message to Slack channel", required_scope=PermissionScope.WRITE, risk_level=RiskLevel.HIGH),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "Slack not connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.post("https://slack.com/api/auth.test", headers={"Authorization": f"Bearer {tokens['access_token']}"})
            lat = round((time.perf_counter() - t0) * 1000, 2)
            data = resp.json()
            if data.get("ok"):
                return PluginHealth(self.plugin_id, "CONNECTED", True, f"Workspace: {data.get('team')}", lat)
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, data.get("error", "Auth failed"), lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id}
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "list_channels":
                resp = await client.get("https://slack.com/api/conversations.list", headers=headers)
                resp.raise_for_status()
                return resp.json()
            if operation == "post_message":
                resp = await client.post(
                    "https://slack.com/api/chat.postMessage",
                    json={"channel": params["channel"], "text": params["text"]},
                    headers=headers,
                )
                resp.raise_for_status()
                return resp.json()
        return {"error": f"Unsupported Slack operation: {operation}"}
