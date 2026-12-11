from __future__ import annotations

from typing import Any

from backend.app.agents.base import BaseSynapseAgent
from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.execution.tool_registry import ToolSpec, tool_registry
from backend.app.research.engine import research_engine


async def _research_synthesize(params: dict[str, Any]) -> dict[str, Any]:
    query = str(params.get("raw_objective") or params.get("objective") or "SYNAPSE system overview")
    include_web = bool(params.get("include_web", False))
    result = await research_engine.research(query=query, include_web=include_web)
    return {"ok": True, **result}


class ResearchAgent(BaseSynapseAgent):
    agent_id = "research_agent"
    name = "RESEARCH AGENT"
    role = "Multi-source synthesis, source confidence scoring, and knowledge graph extraction"
    assigned_tools = ["research.synthesize"]
    allowed_scopes = {PermissionScope.READ}
    read_only = True


def register_research_tools() -> None:
    tool_registry.register(
        ToolSpec(
            name="research.synthesize",
            description="Research topic across memory, documents, and web sources with KG extraction",
            agent_id="research_agent",
            required_scope=PermissionScope.READ,
            risk_level=RiskLevel.LOW,
            action_type="research_read",
            handler=_research_synthesize,
        )
    )


research_agent = ResearchAgent()
