from __future__ import annotations

from backend.app.integrations.discord import DiscordPlugin
from backend.app.integrations.github import GitHubPlugin
from backend.app.integrations.gmail import GmailPlugin
from backend.app.integrations.google_calendar import GoogleCalendarPlugin
from backend.app.integrations.google_drive import GoogleDrivePlugin
from backend.app.integrations.microsoft import MicrosoftOneDrivePlugin, MicrosoftOutlookPlugin
from backend.app.integrations.notion import NotionPlugin
from backend.app.integrations.slack import SlackPlugin
from backend.app.integrations.spotify import SpotifyPlugin
from plugins.registry import plugin_registry


def register_builtin_plugins() -> None:
    """Register all 10 built-in application connectors into PluginRegistry."""
    plugins = [
        GmailPlugin(),
        GoogleCalendarPlugin(),
        GoogleDrivePlugin(),
        GitHubPlugin(),
        NotionPlugin(),
        SpotifyPlugin(),
        SlackPlugin(),
        DiscordPlugin(),
        MicrosoftOutlookPlugin(),
        MicrosoftOneDrivePlugin(),
    ]
    for p in plugins:
        plugin_registry.register(p)
