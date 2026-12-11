from __future__ import annotations

import time
from typing import Any

import httpx

from backend.app.core.permissions import PermissionScope, RiskLevel
from plugins.plugin_interface import OAuthConfig, PluginHealth, PluginInterface, PluginOperation


class GoogleDrivePlugin(PluginInterface):
    plugin_id = "google_drive"
    name = "Google Drive"
    category = "Storage"
    description = "Search, inspect, upload, and organize Google Drive files."
    rate_limit_per_minute = 60
    oauth_config = OAuthConfig(
        auth_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        client_id_env="GOOGLE_CLIENT_ID",
        client_secret_env="GOOGLE_CLIENT_SECRET",
        default_scopes=["https://www.googleapis.com/auth/drive.file"],
    )
    operations = [
        PluginOperation(name="search_files", description="Search Drive files", required_scope=PermissionScope.READ),
        PluginOperation(name="create_folder", description="Create folder", required_scope=PermissionScope.WRITE, risk_level=RiskLevel.MEDIUM),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "Google Drive not connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    "https://www.googleapis.com/drive/v3/about",
                    params={"fields": "user"},
                    headers={"Authorization": f"Bearer {tokens['access_token']}"},
                )
            lat = round((time.perf_counter() - t0) * 1000, 2)
            if resp.status_code == 200:
                return PluginHealth(self.plugin_id, "CONNECTED", True, "Drive API active", lat)
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, f"Drive auth HTTP {resp.status_code}", lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id}
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "search_files":
                resp = await client.get(
                    "https://www.googleapis.com/drive/v3/files",
                    params={"q": params.get("query", "trashed=false"), "pageSize": int(params.get("limit", 10))},
                    headers=headers,
                )
                resp.raise_for_status()
                return {"ok": True, "files": resp.json().get("files", [])}
            if operation == "create_folder":
                resp = await client.post(
                    "https://www.googleapis.com/drive/v3/files",
                    json={"name": params["name"], "mimeType": "application/vnd.google-apps.folder"},
                    headers=headers,
                )
                resp.raise_for_status()
                return {"ok": True, "folder": resp.json()}
        return {"error": f"Unsupported Drive operation: {operation}"}
