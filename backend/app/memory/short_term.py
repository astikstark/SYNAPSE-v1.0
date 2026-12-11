from __future__ import annotations

import json
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any

from backend.app.core.config import get_settings


class ShortTermMemory:
    """Ephemeral session & active conversation context backed by Redis with in-process fallback."""

    def __init__(self, max_turns: int = 30) -> None:
        self._max_turns = max_turns
        self._conversations: dict[str, deque[dict[str, Any]]] = defaultdict(lambda: deque(maxlen=max_turns))
        self._plans: dict[str, dict[str, Any]] = {}
        self._redis: Any = None
        self._redis_retry_after: float = 0.0

    def _get_redis(self) -> Any:
        import time

        if time.monotonic() < self._redis_retry_after:
            return None
        if self._redis is None:
            try:
                import redis.asyncio as aioredis

                self._redis = aioredis.from_url(
                    get_settings().redis_url,
                    decode_responses=True,
                    socket_connect_timeout=0.4,
                    socket_timeout=0.4,
                )
            except Exception:
                self._redis = False
        return self._redis if self._redis is not False else None

    async def append_turn(self, session_key: str, role: str, content: str, metadata: dict[str, Any] | None = None) -> None:
        entry = {
            "role": role,
            "content": content,
            "metadata": metadata or {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "ephemeral": True,  # Never auto-promoted to long-term permanent memory
        }
        self._conversations[session_key].append(entry)
        client = self._get_redis()
        if client is not None:
            import asyncio
            import time

            try:
                key = f"synapse:stm:{session_key}"
                await asyncio.wait_for(client.rpush(key, json.dumps(entry)), timeout=0.5)
                await asyncio.wait_for(client.ltrim(key, -self._max_turns, -1), timeout=0.5)
                await asyncio.wait_for(client.expire(key, 86400), timeout=0.5)
            except Exception:
                self._redis_retry_after = time.monotonic() + 30.0

    async def get_recent_turns(self, session_key: str, limit: int = 12) -> list[dict[str, Any]]:
        client = self._get_redis()
        if client is not None:
            import asyncio
            import time

            try:
                raw = await asyncio.wait_for(client.lrange(f"synapse:stm:{session_key}", -limit, -1), timeout=0.5)
                if raw:
                    return [json.loads(r) for r in raw]
            except Exception:
                self._redis_retry_after = time.monotonic() + 30.0
        return list(self._conversations[session_key])[-limit:]

    async def set_active_plan(self, session_key: str, plan: dict[str, Any]) -> None:
        self._plans[session_key] = plan

    async def get_active_plan(self, session_key: str) -> dict[str, Any] | None:
        return self._plans.get(session_key)


short_term_memory = ShortTermMemory()
