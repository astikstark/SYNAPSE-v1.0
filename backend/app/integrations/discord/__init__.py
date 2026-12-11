from __future__ import annotations

import time
from typing import Any

import httpx

from backend.app.core.permissions import PermissionScope, RiskLevel
from plugins.plugin_interface import OAuthConfig, PluginHealth, PluginInterface, PluginOperation


class DiscordPlugin(PluginInterface):
    plugin_id = "discord"
    name = "Discord"
    category = "Communication"
    description = "Read server channels and post approved updates via Discord API."
    rate_limit_per_minute = 50
    oauth_config = OAuthConfig(
        auth_url="https://discord.com/api/oauth2/authorize",
        token_url="https://discord.com/api/oauth2/token",
        client_id_env="DISCORD_CLIENT_ID",
        client_secret_env="DISCORD_CLIENT_SECRET",
        default_scopes=["identify", "guilds", "messages.read"],
    )
    operations = [
        PluginOperation(name="list_guilds", description="List connected Discord servers", required_scope=PermissionScope.READ),
        PluginOperation(name="send_message", description="Send Discord channel message", required_scope=PermissionScope.WRITE, risk_level=RiskLevel.HIGH),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "Discord not connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get("https://discord.com/api/v10/users/@me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
            lat = round((time.perf_counter() - t0) * 1000, 2)
            if resp.status_code == 200:
                return PluginHealth(self.plugin_id, "CONNECTED", True, "Discord connected", lat)
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, f"Discord HTTP {resp.status_code}", lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id}
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "list_guilds":
                resp = await client.get("https://discord.com/api/v10/users/@me/guilds", headers=headers)
                resp.raise_for_status()
                return {"ok": True, "guilds": resp.json()}
            if operation == "send_message":
                channel_id = params["channel_id"]
                resp = await client.post(
                    f"https://discord.com/api/v10/channels/{channel_id}/messages",
                    json={"content": params["content"]},
                    headers=headers,
                )
                resp.raise_for_status()
                return {"ok": True, "message": resp.json()}
        return {"error": f"Unsupported Discord operation: {operation}"}
