from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.core.config import get_settings
from backend.app.core.permissions import RiskLevel
from backend.app.intelligence.model_router import ModelRequest, ModelRouter
from backend.app.intelligence.reasoning import nlu_engine
from backend.app.intelligence.task_decomposer import TaskNode, task_decomposer


@pytest.mark.asyncio
async def test_model_router_hybrid_cloud_local_routing(monkeypatch: pytest.MonkeyPatch) -> None:
    router = ModelRouter()
    monkeypatch.setattr(router, "probe_ollama", AsyncMock(return_value=(True, ["qwen2.5:3b"])))
    monkeypatch.setattr(router, "available_cloud_providers", lambda: ["gemini", "openai"])

    # Privacy-sensitive requests prioritize local Ollama in HYBRID mode
    candidates, reason = await router.select_route(
        ModelRequest(prompt="Analyze private tax receipt", operating_mode="HYBRID", privacy_sensitive=True, internet_available=True)
    )
    assert candidates[0][0] == "ollama"
    assert "privacy" in reason.lower()

    # High-complexity requests prioritize cloud when online & keys configured
    candidates_hi, _ = await router.select_route(
        ModelRequest(prompt="Deep multi-source strategic synthesis", operating_mode="HYBRID", complexity="high", internet_available=True)
    )
    assert candidates_hi[0][0] == "gemini"

    # Offline HYBRID falls back to local Ollama
    candidates_off, _ = await router.select_route(
        ModelRequest(prompt="Summarize offline", operating_mode="HYBRID", complexity="high", internet_available=False)
    )
    assert candidates_off == [("ollama", get_settings().ollama_default_model)]


@pytest.mark.asyncio
async def test_model_router_fallback_on_cloud_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    router = ModelRouter()
    monkeypatch.setattr(router, "probe_ollama", AsyncMock(return_value=(True, ["qwen2.5:3b"])))
    monkeypatch.setattr(router, "available_cloud_providers", lambda: ["gemini"])

    with (
        patch.object(router, "_call_gemini", AsyncMock(side_effect=RuntimeError("Cloud quota 429"))),
        patch.object(router, "_call_ollama", AsyncMock(return_value=("Fallback local answer", {"prompt_tokens": 5, "completion_tokens": 4, "total_tokens": 9}))),
    ):
        resp = await router.generate(ModelRequest(prompt="Complex analysis", operating_mode="HYBRID", complexity="high"))
        assert resp.provider == "ollama"
        assert resp.is_local is True
        assert resp.fallback_used is True
        assert "Fallback local answer" in resp.text


@pytest.mark.asyncio
async def test_nlu_and_task_decomposer_dag() -> None:
    parsed, _ = await nlu_engine.parse_objective("Send an email to Alice and check my calendar schedule", use_llm=False)
    assert "communication_agent" in parsed.target_agents
    assert "calendar_agent" in parsed.target_agents
    assert parsed.risk_level == RiskLevel.HIGH

    dag = task_decomposer.decompose("Send an email to Alice and check my calendar schedule", parsed)
    assert len(dag.topological_layers) >= 2
    assert any(n.agent_id == "security_agent" for n in dag.nodes)

    # Cycle detection
    with pytest.raises(ValueError, match="Cycle detected"):
        task_decomposer.topological_sort(
            [
                TaskNode(task_id="a", objective="A", agent_id="research_agent", dependencies=["b"]),
                TaskNode(task_id="b", objective="B", agent_id="research_agent", dependencies=["a"]),
            ]
        )
