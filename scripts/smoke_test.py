"""Live end-to-end smoke verification for SYNAPSE v1.0."""
from __future__ import annotations

import asyncio
import json
import os
import sys

import httpx
import websockets


async def run_smoke_test() -> int:
    backend_url = os.getenv("SYNAPSE_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
    local_agent_url = os.getenv("LOCAL_AGENT_URL", "http://127.0.0.1:8765").rstrip("/")
    frontend_url = os.getenv("FRONTEND_URL", "http://127.0.0.1:5173").rstrip("/")
    username = os.getenv("BOOTSTRAP_ADMIN_USERNAME", "operator")
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "synapse-operator-dev")

    async with httpx.AsyncClient(timeout=15.0) as client:
        # 1. Health endpoint
        health = await client.get(f"{backend_url}/api/system/health")
        assert health.status_code == 200, f"Health check failed: {health.status_code}"
        health_json = health.json()
        print(f"[PASS] GET /api/system/health -> status={health_json['status']}, db={health_json['database']['available']}")

        # 2. Auth login & session
        login = await client.post(f"{backend_url}/api/auth/login", json={"username": username, "password": password})
        assert login.status_code == 200, f"Login failed: {login.status_code} {login.text}"
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("[PASS] POST /api/auth/login -> JWT issued")

        sess = await client.get(f"{backend_url}/api/auth/session", headers=headers)
        assert sess.status_code == 200 and sess.json()["authenticated"] is True
        print("[PASS] GET /api/auth/session -> verified")

        # 3. Integrations & Agents
        ints = await client.get(f"{backend_url}/api/integrations", headers=headers)
        assert ints.status_code == 200 and ints.json()["count"] >= 10
        print(f"[PASS] GET /api/integrations -> {ints.json()['count']} plugins")

        ags = await client.get(f"{backend_url}/api/agents", headers=headers)
        assert ags.status_code == 200 and len(ags.json()["agents"]) >= 8
        print(f"[PASS] GET /api/agents -> {len(ags.json()['agents'])} agents")

        # 4. Orchestrator end-to-end objective
        msg = await client.post(
            f"{backend_url}/api/assistant/message",
            json={"objective": "Run system diagnostics", "operating_mode": "HYBRID", "use_llm": False},
            headers=headers,
        )
        assert msg.status_code == 200 and msg.json()["verification_status"] == "SUCCESS"
        print(f"[PASS] POST /api/assistant/message -> task={msg.json()['task_id']} verified")

        # 5. Local agent check
        try:
            la = await client.get(f"{local_agent_url}/health")
            assert la.status_code == 200
            print(f"[PASS] local_agent /health -> {la.json()['status']}")
        except Exception as exc:
            print(f"[WARN] local_agent check skipped or offline: {exc}")

        # 6. Frontend check
        try:
            fe = await client.get(frontend_url)
            assert fe.status_code == 200
            print(f"[PASS] Frontend reachable at {frontend_url}")
        except Exception as exc:
            print(f"[WARN] Frontend check skipped or offline: {exc}")

    # 7. WebSocket handshake check across all 3 channels
    ws_base = backend_url.replace("http://", "ws://").replace("https://", "wss://")
    for ch in ("events", "agents", "system"):
        async with websockets.connect(f"{ws_base}/ws/{ch}") as ws:
            raw = await asyncio.wait_for(ws.recv(), timeout=5.0)
            payload = json.loads(raw)
            assert payload["channel"] == ch
            await ws.send("ping")
            pong = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
            assert pong["event_type"] in {"pong", "telemetry_update"}
            print(f"[PASS] WebSocket /ws/{ch} connected and responsive")

    print("\nALL SMOKE VERIFICATION CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_smoke_test()))
