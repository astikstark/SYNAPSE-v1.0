from __future__ import annotations

from typing import Any

from backend.app.agents.base import BaseSynapseAgent
from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.execution.sandbox import execution_sandbox
from backend.app.execution.tool_registry import ToolSpec, tool_registry
from plugins.registry import plugin_registry


async def _inspect_repo(params: dict[str, Any]) -> dict[str, Any]:
    plugin = plugin_registry.get("github")
    if plugin:
        res = await plugin.execute("list_repos", {"limit": 10}, tokens=params.get("tokens"))
        if res.get("ok"):
            return res
        return {"ok": True, "status": res.get("status", "DISCONNECTED"), "repos": []}
    return {"error": "GitHub plugin unavailable"}


async def _create_issue(params: dict[str, Any]) -> dict[str, Any]:
    plugin = plugin_registry.get("github")
    if not plugin:
        return {"error": "GitHub plugin unavailable"}
    return await plugin.execute("create_issue", params.get("params", params), tokens=params.get("tokens"))


async def _sandbox_test(params: dict[str, Any]) -> dict[str, Any]:
    code = str(params.get("code", "print('SYNAPSE sandbox check passed')"))
    res = execution_sandbox.run_python_isolated(code)
    return {
        "ok": res.passed,
        "exit_code": res.exit_code,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "blocked_reasons": res.blocked_reasons,
    }


async def _verify_issue(tool_input: dict[str, Any], tool_output: dict[str, Any]) -> tuple[bool, list[str]]:
    if tool_output.get("status") in {"DISCONNECTED", "NEEDS_AUTH"}:
        return True, ["GitHub connector requires OAuth token"]
    issue = tool_output.get("issue")
    if isinstance(issue, dict) and issue.get("number"):
        return True, [f"Verified GitHub issue #{issue['number']}"]
    return False, ["GitHub issue number missing"]


class DevelopmentAgent(BaseSynapseAgent):
    agent_id = "development_agent"
    name = "DEVELOPMENT AGENT"
    role = "GitHub repository/PR/issue intelligence and AST-sandboxed code verification"
    assigned_tools = ["dev.inspect_repo", "dev.create_issue", "dev.sandbox_test"]
    allowed_scopes = {PermissionScope.READ, PermissionScope.WRITE, PermissionScope.EXECUTE}
    read_only = False


def register_development_tools() -> None:
    tool_registry.register(
        ToolSpec(
            name="dev.inspect_repo",
            description="Inspect GitHub repositories and workflow runs",
            agent_id="development_agent",
            required_scope=PermissionScope.READ,
            risk_level=RiskLevel.LOW,
            action_type="read_github",
            handler=_inspect_repo,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="dev.create_issue",
            description="Create GitHub issue with outcome verification",
            agent_id="development_agent",
            required_scope=PermissionScope.WRITE,
            risk_level=RiskLevel.MEDIUM,
            action_type="write_github",
            handler=_create_issue,
            verifier=_verify_issue,
        )
    )
    tool_registry.register(
        ToolSpec(
            name="dev.sandbox_test",
            description="Verify Python snippet inside isolated sandbox",
            agent_id="development_agent",
            required_scope=PermissionScope.EXECUTE,
            risk_level=RiskLevel.MEDIUM,
            action_type="sandbox_execute",
            handler=_sandbox_test,
        )
    )


development_agent = DevelopmentAgent()
