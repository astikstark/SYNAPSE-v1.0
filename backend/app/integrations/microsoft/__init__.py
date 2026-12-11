from __future__ import annotations

import time
from typing import Any

import httpx

from backend.app.core.permissions import PermissionScope, RiskLevel
from plugins.plugin_interface import OAuthConfig, PluginHealth, PluginInterface, PluginOperation


class MicrosoftOutlookPlugin(PluginInterface):
    plugin_id = "outlook"
    name = "Microsoft Outlook"
    category = "Communication"
    description = "Read, search, draft, and send Outlook mail via Microsoft Graph."
    rate_limit_per_minute = 60
    oauth_config = OAuthConfig(
        auth_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
        client_id_env="MICROSOFT_CLIENT_ID",
        client_secret_env="MICROSOFT_CLIENT_SECRET",
        default_scopes=["Mail.Read", "Mail.Send", "User.Read"],
    )
    operations = [
        PluginOperation(name="list_messages", description="List Outlook messages", required_scope=PermissionScope.READ),
        PluginOperation(name="send_mail", description="Send Outlook email", required_scope=PermissionScope.WRITE, risk_level=RiskLevel.HIGH),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "Outlook not connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get("https://graph.microsoft.com/v1.0/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
            lat = round((time.perf_counter() - t0) * 1000, 2)
            if resp.status_code == 200:
                return PluginHealth(self.plugin_id, "CONNECTED", True, "Microsoft Graph Outlook connected", lat)
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, f"Graph HTTP {resp.status_code}", lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id}
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "list_messages":
                resp = await client.get("https://graph.microsoft.com/v1.0/me/messages", params={"$top": int(params.get("limit", 10))}, headers=headers)
                resp.raise_for_status()
                return {"ok": True, "messages": resp.json().get("value", [])}
            if operation == "send_mail":
                payload = {
                    "message": {
                        "subject": params.get("subject", ""),
                        "body": {"contentType": "Text", "content": params.get("body", "")},
                        "toRecipients": [{"emailAddress": {"address": params["to"]}}],
                    }
                }
                resp = await client.post("https://graph.microsoft.com/v1.0/me/sendMail", json=payload, headers=headers)
                resp.raise_for_status()
                return {"ok": True}
        return {"error": f"Unsupported Outlook operation: {operation}"}


class MicrosoftOneDrivePlugin(PluginInterface):
    plugin_id = "onedrive"
    name = "Microsoft OneDrive"
    category = "Storage"
    description = "Search and manage OneDrive cloud files via Microsoft Graph."
    rate_limit_per_minute = 60
    oauth_config = OAuthConfig(
        auth_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
        client_id_env="MICROSOFT_CLIENT_ID",
        client_secret_env="MICROSOFT_CLIENT_SECRET",
        default_scopes=["Files.ReadWrite", "User.Read"],
    )
    operations = [
        PluginOperation(name="search_files", description="Search OneDrive items", required_scope=PermissionScope.READ),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "OneDrive not connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get("https://graph.microsoft.com/v1.0/me/drive", headers={"Authorization": f"Bearer {tokens['access_token']}"})
            lat = round((time.perf_counter() - t0) * 1000, 2)
            if resp.status_code == 200:
                return PluginHealth(self.plugin_id, "CONNECTED", True, "OneDrive connected", lat)
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, f"Graph HTTP {resp.status_code}", lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id}
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "search_files":
                q = params.get("query", "")
                resp = await client.get(f"https://graph.microsoft.com/v1.0/me/drive/root/search(q='{q}')", headers=headers)
                resp.raise_for_status()
                return {"ok": True, "items": resp.json().get("value", [])}
        return {"error": f"Unsupported OneDrive operation: {operation}"}
