from __future__ import annotations

from typing import Any

from backend.app.agents.base import BaseSynapseAgent
from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.execution.tool_registry import ToolSpec, tool_registry
from backend.app.memory.semantic import semantic_memory


async def _retrieve_memory(params: dict[str, Any]) -> dict[str, Any]:
    query = str(params.get("raw_objective") or params.get("objective") or "")
    hits = await semantic_memory.search(query, top_k=5)
    return {"ok": True, "semantic_hits": hits, "count": len(hits)}


async def _commit_memory(params: dict[str, Any]) -> dict[str, Any]:
    if not params.get("approved_by_user", False):
        return {"error": "Memory persistence requires explicit user confirmation (approved_by_user=True)"}
    doc_id = str(params.get("id", "mem-approved"))
    content = str(params.get("content", ""))
    await semantic_memory.index_document(doc_id, content, {"title": params.get("title", "Approved Memory")})
    return {"ok": True, "id": doc_id, "persisted": True}


class MemoryAgent(BaseSynapseAgent):
    agent_id = "memory_agent"
    name = "MEMORY AGENT"
    role = "Hybrid retrieval across short-term, long-term, semantic, and procedural memory"
    assigned_tools = ["memory.retrieve", "memory.commit_approved"]
    allowed_scopes = {PermissionScope.READ, PermissionScope.WRITE}
    read_only = False


def register_memory_tools() -> None:
    tool_registry.register(
        ToolSpec(
            name="memory.retrieve",
            description="Retrieve relevant hybrid memory entries",
            agent_id="memory_agent",
            required_scope=PermissionScope.READ,
            risk_level=RiskLevel.LOW,
            action_type="memory_read",
            handler=_retrieve_memory,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="memory.commit_approved",
            description="Persist user-approved memory record",
            agent_id="memory_agent",
            required_scope=PermissionScope.WRITE,
            risk_level=RiskLevel.MEDIUM,
            action_type="memory_write",
            handler=_commit_memory,
        )
    )


memory_agent = MemoryAgent()
