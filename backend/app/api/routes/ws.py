from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.app.core.event_bus import event_bus
from backend.app.monitoring.metrics import fetch_live_system_metrics

router = APIRouter(tags=["websockets"])


async def _handle_ws_channel(channel: str, websocket: WebSocket, send_initial_metrics: bool = False) -> None:
    await event_bus.connect(channel, websocket)
    try:
        # Send handshake event + recent history
        await websocket.send_text(
            json.dumps(
                {
                    "event_type": "connected",
                    "channel": channel,
                    "source": "synapse_ws",
                    "message": f"Subscribed to /ws/{channel}",
                    "recent": event_bus.recent_events(limit=15, channel=None if channel == "events" else channel),
                }
            )
        )
        if send_initial_metrics:
            metrics = await fetch_live_system_metrics()
            await websocket.send_text(
                json.dumps(
                    {
                        "event_type": "telemetry_update",
                        "channel": "system",
                        "source": "monitor",
                        "payload": metrics,
                    }
                )
            )

        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
                if msg.strip().lower() == "ping":
                    await websocket.send_text(json.dumps({"event_type": "pong", "channel": channel}))
            except asyncio.TimeoutError:
                if send_initial_metrics:
                    metrics = await fetch_live_system_metrics()
                    await websocket.send_text(
                        json.dumps(
                            {
                                "event_type": "telemetry_update",
                                "channel": "system",
                                "source": "monitor",
                                "payload": metrics,
                            }
                        )
                    )
    except WebSocketDisconnect:
        pass
    finally:
        await event_bus.disconnect(channel, websocket)


@router.websocket("/ws/events")
async def ws_events(websocket: WebSocket) -> None:
    await _handle_ws_channel("events", websocket)


@router.websocket("/ws/agents")
async def ws_agents(websocket: WebSocket) -> None:
    await _handle_ws_channel("agents", websocket)


@router.websocket("/ws/system")
async def ws_system(websocket: WebSocket) -> None:
    await _handle_ws_channel("system", websocket, send_initial_metrics=True)
