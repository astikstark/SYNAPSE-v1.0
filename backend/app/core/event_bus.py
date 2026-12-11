from __future__ import annotations

import asyncio
import json
import uuid
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket


@dataclass
class SynapseEvent:
    channel: str
    event_type: str
    source: str
    message: str
    payload: dict[str, Any] = field(default_factory=dict)
    severity: str = "INFO"
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EventBus:
    """Async event bus routing live events to WebSockets, memory buffer, and optional Redis."""

    def __init__(self, max_history: int = 500) -> None:
        self._connections: dict[str, set[WebSocket]] = {
            "events": set(),
            "agents": set(),
            "system": set(),
        }
        self._history: deque[dict[str, Any]] = deque(maxlen=max_history)
        self._lock = asyncio.Lock()
        self._redis_client: Any = None
        self._redis_retry_after: float = 0.0

    def configure_redis(self, redis_url: str) -> None:
        try:
            import redis.asyncio as aioredis

            self._redis_client = aioredis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=0.4,
                socket_timeout=0.4,
            )
            self._redis_retry_after = 0.0
        except Exception:
            self._redis_client = None

    async def connect(self, channel: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.setdefault(channel, set()).add(websocket)

    async def disconnect(self, channel: str, websocket: WebSocket) -> None:
        async with self._lock:
            if channel in self._connections:
                self._connections[channel].discard(websocket)

    async def publish(
        self,
        channel: str,
        event_type: str,
        source: str,
        message: str,
        payload: dict[str, Any] | None = None,
        severity: str = "INFO",
    ) -> dict[str, Any]:
        event = SynapseEvent(
            channel=channel,
            event_type=event_type,
            source=source,
            message=message,
            payload=payload or {},
            severity=severity,
        )
        data = event.to_dict()
        self._history.appendleft(data)

        # Broadcast to requested channel AND aggregate 'events' stream
        targets = {channel, "events"}
        dead: list[tuple[str, WebSocket]] = []
        serialized = json.dumps(data)

        async with self._lock:
            for ch in targets:
                for ws in list(self._connections.get(ch, set())):
                    try:
                        await ws.send_text(serialized)
                    except Exception:
                        dead.append((ch, ws))
            for ch, ws in dead:
                self._connections.get(ch, set()).discard(ws)

        if self._redis_client is not None:
            import time

            now = time.monotonic()
            if now >= self._redis_retry_after:
                try:
                    await asyncio.wait_for(self._redis_client.publish(f"synapse:{channel}", serialized), timeout=0.5)
                except Exception:
                    self._redis_retry_after = now + 30.0

        return data

    def recent_events(self, limit: int = 100, channel: str | None = None) -> list[dict[str, Any]]:
        items = list(self._history)
        if channel:
            items = [item for item in items if item.get("channel") == channel]
        return items[:limit]

    def connection_counts(self) -> dict[str, int]:
        return {ch: len(conns) for ch, conns in self._connections.items()}


event_bus = EventBus()
