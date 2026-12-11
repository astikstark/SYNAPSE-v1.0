from __future__ import annotations

from typing import Any

import httpx

from backend.app.agents.base import BaseSynapseAgent
from backend.app.core.config import get_settings
from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.execution.tool_registry import ToolSpec, tool_registry
from backend.app.monitoring.metrics import fetch_live_system_metrics


async def _call_local_agent(
    method: str,
    path: str,
    json_body: dict[str, Any] | None = None,
    timeout: float = 8.0,
) -> dict[str, Any]:
    settings = get_settings()
    headers = {"X-Synapse-Agent-Token": settings.local_agent_token}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.request(method, f"{settings.local_agent_url}{path}", json=json_body, headers=headers)
            if resp.status_code == 200:
                return resp.json()
            return {"error": f"local_agent HTTP {resp.status_code}: {resp.text}"}
    except Exception as exc:
        return {"status": "OFFLINE", "error": f"Windows local_agent unreachable: {exc}"}


async def _system_diagnostics(params: dict[str, Any]) -> dict[str, Any]:
    metrics = await fetch_live_system_metrics()
    return {"ok": True, "telemetry": metrics}


async def _search_files(params: dict[str, Any]) -> dict[str, Any]:
    query = params.get("query") or params.get("raw_objective") or ""
    res = await _call_local_agent("POST", "/files/search", {"query": query, "limit": 20})
    if res.get("status") == "OFFLINE":
        return {"ok": True, "status": "DISCONNECTED", "files": [], "message": res["error"]}
    return {"ok": True, **res}


async def _organize_files(params: dict[str, Any]) -> dict[str, Any]:
    res = await _call_local_agent("POST", "/files/organize", params.get("params", params))
    return res


async def _launch_application(params: dict[str, Any]) -> dict[str, Any]:
    entities = params.get("entities") if isinstance(params.get("entities"), dict) else {}
    app_name = (
        params.get("app")
        or (entities.get("app_name") if entities else None)
        or params.get("raw_objective")
        or params.get("objective")
        or ""
    )
    return await _call_local_agent("POST", "/apps/launch", {"target": str(app_name)}, timeout=10.0)


async def _verify_app_launch(tool_input: dict[str, Any], tool_output: dict[str, Any]) -> tuple[bool, list[str]]:
    if not tool_output.get("ok"):
        return False, [str(tool_output.get("error") or "Application launch failed")]
    method = tool_output.get("launch_method", "process")
    target = tool_output.get("app") or tool_output.get("url") or "application"
    ident = tool_output.get("app_id") or tool_output.get("pid") or tool_output.get("url") or tool_output.get("protocol")
    return True, [f"Verified launch of '{target}' via {method} ({ident})"]


async def _run_command(params: dict[str, Any]) -> dict[str, Any]:
    cmd = params.get("command") or params.get("raw_objective", "")
    return await _call_local_agent("POST", "/commands/run", {"command": cmd, "approved": True})


class SystemAgent(BaseSynapseAgent):
    agent_id = "system_agent"
    name = "SYSTEM AGENT"
    role = "Windows telemetry, local file intelligence, app launching, and risk-gated commands"
    assigned_tools = [
        "system.diagnostics",
        "system.search_files",
        "system.organize_files",
        "system.launch_application",
        "system.run_command",
    ]
    allowed_scopes = {PermissionScope.READ, PermissionScope.WRITE, PermissionScope.EXECUTE}
    read_only = False

    async def build_tool_input(self, tool_name: str, node: Any, context: dict[str, Any]) -> dict[str, Any]:
        base = await super().build_tool_input(tool_name, node, context)
        base["entities"] = context.get("entities", {})
        return base


def register_system_tools() -> None:
    tool_registry.register(
        ToolSpec(
            name="system.diagnostics",
            description="Collect real-time Windows CPU/GPU/VRAM/RAM/Disk/Network diagnostics",
            agent_id="system_agent",
            required_scope=PermissionScope.READ,
            risk_level=RiskLevel.LOW,
            action_type="system_read",
            handler=_system_diagnostics,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="system.search_files",
            description="Search local Windows directories and indexed files",
            agent_id="system_agent",
            required_scope=PermissionScope.READ,
            risk_level=RiskLevel.LOW,
            action_type="file_search",
            handler=_search_files,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="system.organize_files",
            description="Organize/move files in local folders (requires approval)",
            agent_id="system_agent",
            required_scope=PermissionScope.WRITE,
            risk_level=RiskLevel.HIGH,
            action_type="move_file",
            handler=_organize_files,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="system.launch_application",
            description="Launch installed Windows application, workspace, or URL",
            agent_id="system_agent",
            required_scope=PermissionScope.EXECUTE,
            risk_level=RiskLevel.LOW,
            action_type="launch_app",
            handler=_launch_application,
            verifier=_verify_app_launch,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="system.run_command",
            description="Execute high-risk system command on Windows host (strictly gated)",
            agent_id="system_agent",
            required_scope=PermissionScope.EXECUTE,
            risk_level=RiskLevel.HIGH,
            action_type="command_high",
            handler=_run_command,
        )
    )


system_agent = SystemAgent()
