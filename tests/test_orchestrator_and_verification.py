from __future__ import annotations

import pytest
from httpx import AsyncClient

from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.execution.tool_registry import ToolSpec
from backend.app.execution.verification import VerificationStatus, verification_engine


@pytest.mark.asyncio
async def test_orchestrator_diagnostics_and_verification(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    resp = await client.post(
        "/api/assistant/message",
        json={"objective": "Run system diagnostics", "operating_mode": "LOCAL", "use_llm": False},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "COMPLETED"
    assert data["verification_status"] == "SUCCESS"
    assert len(data["execution_trace"]) >= 1


@pytest.mark.asyncio
async def test_human_approval_interrupt_and_resume(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    # Sending email triggers HIGH-risk approval gate interrupt
    resp = await client.post(
        "/api/assistant/message",
        json={"objective": "Send an email to bob@example.com with status update", "use_llm": False},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "AWAITING_APPROVAL"
    assert data["verification_status"] == "PENDING_APPROVAL"
    approval_id = data["approval_request_id"]
    assert approval_id

    # Approve via API and verify LangGraph resumes and completes
    app_resp = await client.post(f"/api/approvals/{approval_id}/approve", json={}, headers=auth_headers)
    assert app_resp.status_code == 200
    resumed = app_resp.json()["resumed_task"]
    assert resumed["status"] in {"COMPLETED", "PARTIAL_SUCCESS"}


@pytest.mark.asyncio
async def test_halt_all_execution_and_resume(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    halt_resp = await client.post("/api/security/halt", json={"reason": "Pytest emergency halt"}, headers=auth_headers)
    assert halt_resp.status_code == 200
    assert halt_resp.json()["halted"] is True

    blocked = await client.post(
        "/api/assistant/message",
        json={"objective": "Run system diagnostics", "use_llm": False},
        headers=auth_headers,
    )
    assert blocked.status_code == 423

    res_resp = await client.post("/api/security/resume", headers=auth_headers)
    assert res_resp.status_code == 200
    assert res_resp.json()["halted"] is False

    ok_again = await client.post(
        "/api/assistant/message",
        json={"objective": "Run system diagnostics", "use_llm": False},
        headers=auth_headers,
    )
    assert ok_again.status_code == 200


@pytest.mark.asyncio
async def test_verification_engine_rejects_unverified_probe() -> None:
    async def dummy_handler(params):
        return {"ok": True}

    async def probe(tool_input, tool_output):
        return ("created_id" in tool_output, ["Checked created_id existence"])

    spec = ToolSpec(
        name="test.create",
        description="Test verifier",
        agent_id="calendar_agent",
        required_scope=PermissionScope.WRITE,
        risk_level=RiskLevel.MEDIUM,
        action_type="test",
        handler=dummy_handler,
        verifier=probe,
    )
    res = await verification_engine.verify(spec, {}, {"ok": True})
    assert res.status == VerificationStatus.FAILED
    assert res.verified is False


@pytest.mark.asyncio
async def test_open_whatsapp_orchestrator_routes_to_launch_without_gate(
    client: AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_local_agent(method: str, path: str, json_body=None, timeout: float = 8.0):
        assert path == "/apps/launch"
        assert json_body["target"].lower() == "whatsapp"
        return {
            "ok": True,
            "app": "WhatsApp",
            "app_id": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App",
            "pid": 9999,
            "launch_method": "windows_apps_folder",
        }

    monkeypatch.setattr("backend.app.agents.system_agent._call_local_agent", fake_local_agent)
    resp = await client.post(
        "/api/assistant/message",
        json={"objective": "open whatsapp", "operating_mode": "HYBRID", "use_llm": False},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "COMPLETED"
    assert data["verification_status"] == "SUCCESS"
    assert "Launched 'WhatsApp'" in data["result_summary"]
