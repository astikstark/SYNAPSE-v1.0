from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from backend.app.core.permissions import PermissionScope, RiskLevel

ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]
ToolVerifier = Callable[[dict[str, Any], dict[str, Any]], Awaitable[tuple[bool, list[str]]]]


@dataclass
class ToolSpec:
    name: str
    description: str
    agent_id: str
    required_scope: PermissionScope
    risk_level: RiskLevel
    action_type: str
    handler: ToolHandler
    verifier: ToolVerifier | None = None


class ToolRegistry:
    """Central registry mapping tool identifiers to handlers, permission metadata, and verifiers."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def list_tools(self, agent_id: str | None = None) -> list[ToolSpec]:
        tools = list(self._tools.values())
        if agent_id:
            tools = [t for t in tools if t.agent_id == agent_id]
        return tools

    def tool_names(self) -> list[str]:
        return sorted(self._tools.keys())


tool_registry = ToolRegistry()
