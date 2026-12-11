from __future__ import annotations

import time
from typing import Any

import httpx

from backend.app.core.permissions import PermissionScope, RiskLevel
from plugins.plugin_interface import OAuthConfig, PluginHealth, PluginInterface, PluginOperation


class NotionPlugin(PluginInterface):
    plugin_id = "notion"
    name = "Notion"
    category = "Knowledge"
    description = "Search workspace pages, create notes, and update Notion databases."
    rate_limit_per_minute = 30
    oauth_config = OAuthConfig(
        auth_url="https://api.notion.com/v1/oauth/authorize",
        token_url="https://api.notion.com/v1/oauth/token",
        client_id_env="NOTION_CLIENT_ID",
        client_secret_env="NOTION_CLIENT_SECRET",
        default_scopes=["read_content", "insert_content"],
    )
    operations = [
        PluginOperation(name="search", description="Search Notion pages & databases", required_scope=PermissionScope.READ),
        PluginOperation(name="create_page", description="Create Notion page", required_scope=PermissionScope.WRITE, risk_level=RiskLevel.MEDIUM),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "Notion not connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    "https://api.notion.com/v1/users/me",
                    headers={"Authorization": f"Bearer {tokens['access_token']}", "Notion-Version": "2022-06-28"},
                )
            lat = round((time.perf_counter() - t0) * 1000, 2)
            if resp.status_code == 200:
                return PluginHealth(self.plugin_id, "CONNECTED", True, "Notion API connected", lat)
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, f"Notion HTTP {resp.status_code}", lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id}
        headers = {"Authorization": f"Bearer {tokens['access_token']}", "Notion-Version": "2022-06-28"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "search":
                resp = await client.post("https://api.notion.com/v1/search", json={"query": params.get("query", "")}, headers=headers)
                resp.raise_for_status()
                return {"ok": True, "results": resp.json().get("results", [])}
            if operation == "create_page":
                resp = await client.post("https://api.notion.com/v1/pages", json=params["page_payload"], headers=headers)
                resp.raise_for_status()
                return {"ok": True, "page": resp.json()}
        return {"error": f"Unsupported Notion operation: {operation}"}
