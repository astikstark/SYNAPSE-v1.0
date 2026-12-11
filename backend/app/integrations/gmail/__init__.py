from __future__ import annotations

import base64
import time
from email.message import EmailMessage
from typing import Any

import httpx

from backend.app.core.permissions import PermissionScope, RiskLevel
from plugins.plugin_interface import OAuthConfig, PluginHealth, PluginInterface, PluginOperation


class GmailPlugin(PluginInterface):
    plugin_id = "gmail"
    name = "Gmail"
    category = "Communication"
    description = "Search, read, label, draft, and send Gmail messages."
    rate_limit_per_minute = 60
    oauth_config = OAuthConfig(
        auth_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        client_id_env="GOOGLE_CLIENT_ID",
        client_secret_env="GOOGLE_CLIENT_SECRET",
        default_scopes=[
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.compose",
        ],
    )
    operations = [
        PluginOperation(name="search_messages", description="Search inbox threads", required_scope=PermissionScope.READ),
        PluginOperation(name="read_message", description="Read message body safely", required_scope=PermissionScope.READ),
        PluginOperation(name="create_draft", description="Create email draft", required_scope=PermissionScope.WRITE, risk_level=RiskLevel.MEDIUM),
        PluginOperation(name="send_email", description="Send email (requires approval)", required_scope=PermissionScope.WRITE, risk_level=RiskLevel.HIGH),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "No Gmail OAuth token connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    "https://gmail.googleapis.com/gmail/v1/users/me/profile",
                    headers={"Authorization": f"Bearer {tokens['access_token']}"},
                )
            lat = round((time.perf_counter() - t0) * 1000, 2)
            if resp.status_code == 200:
                return PluginHealth(self.plugin_id, "CONNECTED", True, "Gmail profile verified", lat, resp.json())
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, f"Gmail auth status {resp.status_code}", lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id, "operation": operation, "message": "Connect Gmail OAuth credentials in Application Matrix."}
        if not self.check_rate_limit():
            return {"error": "Gmail rate limit exceeded"}

        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "search_messages":
                q = params.get("query", "in:inbox")
                resp = await client.get(
                    "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                    params={"q": q, "maxResults": int(params.get("limit", 10))},
                    headers=headers,
                )
                resp.raise_for_status()
                return {"ok": True, "messages": resp.json().get("messages", [])}
            if operation == "read_message":
                msg_id = params["message_id"]
                resp = await client.get(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{msg_id}", headers=headers)
                resp.raise_for_status()
                raw = resp.json()
                snippet = self.sanitize_external_payload(raw.get("snippet", ""), "gmail")
                return {"ok": True, "id": msg_id, "snippet": snippet["wrapped_text"], "suspicious": snippet["is_suspicious"]}
            if operation in {"create_draft", "send_email"}:
                msg = EmailMessage()
                msg["To"] = params["to"]
                msg["Subject"] = params.get("subject", "(No subject)")
                msg.set_content(params.get("body", ""))
                encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
                endpoint = "drafts" if operation == "create_draft" else "messages/send"
                body = {"message": {"raw": encoded}} if operation == "create_draft" else {"raw": encoded}
                resp = await client.post(f"https://gmail.googleapis.com/gmail/v1/users/me/{endpoint}", json=body, headers=headers)
                resp.raise_for_status()
                return {"ok": True, "result": resp.json()}
        return {"error": f"Unsupported Gmail operation: {operation}"}
