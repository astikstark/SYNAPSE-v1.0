from __future__ import annotations

from typing import Any

from plugins.plugin_interface import PluginHealth, PluginInterface


class PluginRegistry:
    """Thread-safe registry managing all application and custom plugins."""

    def __init__(self) -> None:
        self._plugins: dict[str, PluginInterface] = {}

    def register(self, plugin: PluginInterface) -> None:
        self._plugins[plugin.plugin_id] = plugin

    def get(self, plugin_id: str) -> PluginInterface | None:
        return self._plugins.get(plugin_id)

    def list_plugins(self) -> list[PluginInterface]:
        return list(self._plugins.values())

    def plugin_ids(self) -> list[str]:
        return list(self._plugins.keys())

    async def get_health_summary(self, credentials_map: dict[str, dict[str, Any]] | None = None) -> list[PluginHealth]:
        creds = credentials_map or {}
        results: list[PluginHealth] = []
        for plugin in self._plugins.values():
            results.append(await plugin.health_check(creds.get(plugin.plugin_id)))
        return results


plugin_registry = PluginRegistry()
