from __future__ import annotations

import os
import time
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.core.security import prompt_guard


class OAuthConfig(BaseModel):
    auth_url: str
    token_url: str
    client_id_env: str
    client_secret_env: str
    default_scopes: list[str] = []

    def is_configured(self) -> bool:
        return bool(os.getenv(self.client_id_env) and os.getenv(self.client_secret_env))


class PluginOperation(BaseModel):
    name: str
    description: str
    required_scope: PermissionScope
    risk_level: RiskLevel = RiskLevel.LOW
    input_schema: dict[str, Any] = {}
    output_schema: dict[str, Any] = {}


@dataclass
class PluginHealth:
    plugin_id: str
    status: str  # CONNECTED | NEEDS_AUTH | DISCONNECTED | ERROR
    configured: bool
    message: str
    latency_ms: float = 0.0
    details: dict[str, Any] = field(default_factory=dict)


class PluginInterface(ABC):
    """Contract for all SYNAPSE application integration plugins."""

    plugin_id: str
    name: str
    category: str
    description: str
    oauth_config: OAuthConfig
    operations: list[PluginOperation]
    rate_limit_per_minute: int = 60

    def __init__(self) -> None:
        self._request_timestamps: deque[float] = deque(maxlen=self.rate_limit_per_minute)

    def check_rate_limit(self) -> bool:
        now = time.time()
        while self._request_timestamps and (now - self._request_timestamps[0]) > 60.0:
            self._request_timestamps.popleft()
        if len(self._request_timestamps) >= self.rate_limit_per_minute:
            return False
        self._request_timestamps.append(now)
        return True

    @staticmethod
    def sanitize_external_payload(text: str, source: str) -> dict[str, Any]:
        res = prompt_guard.inspect_and_isolate(text, source=source)
        return {
            "sanitized_text": res.sanitized_text,
            "wrapped_text": res.wrapped_text,
            "is_suspicious": res.is_suspicious,
            "detected_patterns": res.detected_patterns,
        }

    def metadata_dict(self) -> dict[str, Any]:
        return {
            "id": self.plugin_id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "configured": self.oauth_config.is_configured(),
            "default_scopes": self.oauth_config.default_scopes,
            "rate_limit_per_minute": self.rate_limit_per_minute,
            "operations": [op.model_dump() for op in self.operations],
        }

    @abstractmethod
    async def health_check(self, tokens: dict[str, Any] | None = None) -> PluginHealth:
        """Probe OAuth configuration and token validity without crashing when unconfigured."""

    @abstractmethod
    async def execute(self, operation: str, params: dict[str, Any], tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute a named plugin operation with authenticated tokens."""
