from __future__ import annotations

import time
from typing import Any

import httpx

from backend.app.core.permissions import PermissionScope, RiskLevel
from plugins.plugin_interface import OAuthConfig, PluginHealth, PluginInterface, PluginOperation


class SpotifyPlugin(PluginInterface):
    plugin_id = "spotify"
    name = "Spotify"
    category = "Media"
    description = "Search tracks/playlists and control Spotify playback."
    rate_limit_per_minute = 60
    oauth_config = OAuthConfig(
        auth_url="https://accounts.spotify.com/authorize",
        token_url="https://accounts.spotify.com/api/token",
        client_id_env="SPOTIFY_CLIENT_ID",
        client_secret_env="SPOTIFY_CLIENT_SECRET",
        default_scopes=["user-read-playback-state", "user-modify-playback-state", "playlist-read-private"],
    )
    operations = [
        PluginOperation(name="search", description="Search Spotify catalog", required_scope=PermissionScope.READ),
        PluginOperation(name="playback_control", description="Play/Pause/Next track", required_scope=PermissionScope.EXECUTE, risk_level=RiskLevel.LOW),
    ]

    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        if not tokens or not tokens.get("access_token"):
            status = "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED"
            return PluginHealth(self.plugin_id, status, self.oauth_config.is_configured(), "Spotify not connected")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get("https://api.spotify.com/v1/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
            lat = round((time.perf_counter() - t0) * 1000, 2)
            if resp.status_code == 200:
                return PluginHealth(self.plugin_id, "CONNECTED", True, "Spotify connected", lat)
            return PluginHealth(self.plugin_id, "NEEDS_AUTH", True, f"Spotify HTTP {resp.status_code}", lat)
        except Exception as exc:
            return PluginHealth(self.plugin_id, "ERROR", self.oauth_config.is_configured(), str(exc))

    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tokens or not tokens.get("access_token"):
            return {"status": "NEEDS_AUTH" if self.oauth_config.is_configured() else "DISCONNECTED", "provider": self.plugin_id}
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            if operation == "search":
                resp = await client.get(
                    "https://api.spotify.com/v1/search",
                    params={"q": params.get("query", ""), "type": params.get("type", "track"), "limit": int(params.get("limit", 10))},
                    headers=headers,
                )
                resp.raise_for_status()
                return {"ok": True, "results": resp.json()}
            if operation == "playback_control":
                action = params.get("action", "pause")
                method = "POST" if action in {"next", "previous"} else "PUT"
                resp = await client.request(method, f"https://api.spotify.com/v1/me/player/{action}", headers=headers)
                return {"ok": resp.status_code in {200, 202, 204}, "status_code": resp.status_code}
        return {"error": f"Unsupported Spotify operation: {operation}"}
