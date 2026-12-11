from __future__ import annotations

import time
from typing import Any

import httpx

from backend.app.core.permissions import PermissionScope, RiskLevel
from plugins.plugin_interface import OAuthConfig, PluginHealth, PluginInterface, PluginOperation


class GitHubPlugin(PluginInterface):
    plugin_id = "github"
    name = "GitHub"
    category = "Development"
    description = "Inspect repositories, commits, pull requests, issues, and workflow runs."
    rate_limit_per_minute = 60
    oauth_config = OAuthConfig(
        auth_url="https://github.com/login/oauth/authorize",
        token_url="https://github.com/login/oauth/access_token",
        client_id_env="GITHUB_CLIENT_ID",
        client_secret_env="GITHUB_CLIENT_SECRET",
        default_scopes=["repo", "read:user"],
    )
    operations = [
        PluginOperation(name="list_repos", description="List repositories", required_scope=PermissionScope.READ),
        PluginOperation(name="list_issues", description="List repository issues", required_scope=PermissionScope.READ),
        PluginOperation(name="create_issue", description="Create GitHub issue", required_scope=PermissionScope.WRITE, risk_level=RiskLevel.MEDIUM),
        PluginOperation(name="list_workflow_runs", description="Inspect GitHub Actions runs", required_scope=PermissionScope.READ),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "GitHub token not connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    "https://api.github.com/user",
                    headers={"Authorization": f"Bearer {tokens['access_token']}", "Accept": "application/vnd.github+json"},
                )
            lat = round((time.perf_counter() - t0) * 1000, 2)
            if resp.status_code == 200:
                return PluginHealth(self.plugin_id, "CONNECTED", True, f"Authenticated as {resp.json().get('login')}", lat)
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, f"GitHub HTTP {resp.status_code}", lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id}
        headers = {"Authorization": f"Bearer {tokens['access_token']}", "Accept": "application/vnd.github+json"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "list_repos":
                resp = await client.get("https://api.github.com/user/repos", params={"per_page": int(params.get("limit", 10))}, headers=headers)
                resp.raise_for_status()
                return {"ok": True, "repos": [{"full_name": r["full_name"], "stars": r["stargazers_count"]} for r in resp.json()]}
            if operation == "list_issues":
                repo = params["repo"]
                resp = await client.get(f"https://api.github.com/repos/{repo}/issues", headers=headers)
                resp.raise_for_status()
                return {"ok": True, "issues": resp.json()}
            if operation == "create_issue":
                repo = params["repo"]
                resp = await client.post(
                    f"https://api.github.com/repos/{repo}/issues",
                    json={"title": params["title"], "body": params.get("body", "")},
                    headers=headers,
                )
                resp.raise_for_status()
                return {"ok": True, "issue": resp.json()}
            if operation == "list_workflow_runs":
                repo = params["repo"]
                resp = await client.get(f"https://api.github.com/repos/{repo}/actions/runs", headers=headers)
                resp.raise_for_status()
                return {"ok": True, "workflow_runs": resp.json().get("workflow_runs", [])}
        return {"error": f"Unsupported GitHub operation: {operation}"}
