from __future__ import annotations

import uuid
from collections import defaultdict, deque

from pydantic import BaseModel, Field

from backend.app.core.permissions import PermissionScope, RiskLevel
from backend.app.intelligence.reasoning import ParsedObjective


class RetryPolicy(BaseModel):
    max_retries: int = 1
    backoff_seconds: float = 1.0


class TaskNode(BaseModel):
    task_id: str
    objective: str
    agent_id: str
    dependencies: list[str] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    permissions: list[PermissionScope] = Field(default_factory=lambda: [PermissionScope.READ])
    expected_output: str = "Verified structured output"
    timeout_seconds: int = 45
    retry_policy: RetryPolicy = Field(default_factory=RetryPolicy)
    completion_criteria: str = "Post-execution verification passes"
    risk_level: RiskLevel = RiskLevel.LOW


class ExecutionDAG(BaseModel):
    dag_id: str = Field(default_factory=lambda: f"dag-{uuid.uuid4().hex[:10]}")
    objective: str
    nodes: list[TaskNode]
    topological_layers: list[list[str]]


class TaskDecomposer:
    """Decomposes parsed objectives into dependency DAGs with parallel execution layers."""

    AGENT_TOOL_DEFAULTS: dict[str, tuple[str, PermissionScope]] = {
        "communication_agent": ("communication.triage_inbox", PermissionScope.READ),
        "calendar_agent": ("calendar.analyze_schedule", PermissionScope.READ),
        "research_agent": ("research.synthesize", PermissionScope.READ),
        "development_agent": ("dev.inspect_repo", PermissionScope.READ),
        "system_agent": ("system.diagnostics", PermissionScope.READ),
        "memory_agent": ("memory.retrieve", PermissionScope.READ),
        "finance_agent": ("finance.analyze_expenses", PermissionScope.READ),
        "security_agent": ("security.audit_status", PermissionScope.READ),
    }

    def decompose(self, objective: str, parsed: ParsedObjective) -> ExecutionDAG:
        nodes: list[TaskNode] = []
        agent_node_ids: list[str] = []

        # Step 1: Security pre-check node for HIGH/CRITICAL tasks or suspicious commands
        sec_id: str | None = None
        if parsed.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            sec_id = "task-security-preflight"
            nodes.append(
                TaskNode(
                    task_id=sec_id,
                    objective=f"Verify security policy and prompt boundaries for: {parsed.summary}",
                    agent_id="security_agent",
                    dependencies=[],
                    required_tools=["security.audit_status"],
                    permissions=[PermissionScope.READ],
                    expected_output="Policy & risk clearance report",
                    timeout_seconds=15,
                    completion_criteria="Security assessment logged without block",
                    risk_level=RiskLevel.LOW,
                )
            )

        # Step 2: Independent parallel domain agent nodes
        for idx, agent_id in enumerate(parsed.target_agents):
            default_tool, default_scope = self.AGENT_TOOL_DEFAULTS.get(
                agent_id, ("research.synthesize", PermissionScope.READ)
            )
            matching_tools = [t for t in parsed.required_tools if self._tool_matches_agent(t, agent_id)] or [default_tool]
            scope = self._infer_scope(matching_tools, default_scope)
            node_id = f"task-{idx + 1}-{agent_id.replace('_agent', '')}"
            agent_node_ids.append(node_id)
            nodes.append(
                TaskNode(
                    task_id=node_id,
                    objective=f"[{agent_id}] {objective}",
                    agent_id=agent_id,
                    dependencies=[sec_id] if sec_id else [],
                    required_tools=matching_tools,
                    permissions=[scope],
                    expected_output=f"Verified output from {agent_id}",
                    timeout_seconds=45,
                    completion_criteria="Tool output verified and free of errors",
                    risk_level=parsed.risk_level if scope != PermissionScope.READ else RiskLevel.LOW,
                )
            )

        # Step 3: Synthesis node when multiple domain agents execute in parallel
        if len(agent_node_ids) > 1:
            nodes.append(
                TaskNode(
                    task_id="task-synthesis",
                    objective=f"Synthesize multi-agent outputs for: {objective}",
                    agent_id="research_agent",
                    dependencies=agent_node_ids,
                    required_tools=["research.synthesize"],
                    permissions=[PermissionScope.READ],
                    expected_output="Unified verified summary across all domain agents",
                    timeout_seconds=30,
                    completion_criteria="All upstream dependencies verified",
                    risk_level=RiskLevel.LOW,
                )
            )

        layers = self.topological_sort(nodes)
        return ExecutionDAG(objective=objective, nodes=nodes, topological_layers=layers)

    @staticmethod
    def _tool_matches_agent(tool_name: str, agent_id: str) -> bool:
        prefix = agent_id.replace("_agent", "")
        aliases = {"communication": "communication", "calendar": "calendar", "development": "dev", "system": "system", "memory": "memory", "finance": "finance", "security": "security", "research": "research"}
        return tool_name.startswith(aliases.get(prefix, prefix))

    @staticmethod
    def _infer_scope(tools: list[str], default_scope: PermissionScope) -> PermissionScope:
        joined = " ".join(tools).lower()
        if any(k in joined for k in ["run_command", "launch", "execute"]):
            return PermissionScope.EXECUTE
        if any(k in joined for k in ["send", "create", "organize", "delete", "write", "update", "payment"]):
            return PermissionScope.WRITE
        return default_scope

    @staticmethod
    def topological_sort(nodes: list[TaskNode]) -> list[list[str]]:
        """Kahn's algorithm grouping independent nodes into parallel topological layers."""
        node_map = {n.task_id: n for n in nodes}
        in_degree: dict[str, int] = {n.task_id: 0 for n in nodes}
        dependents: dict[str, list[str]] = defaultdict(list)

        for n in nodes:
            for dep in n.dependencies:
                if dep not in node_map:
                    raise ValueError(f"Unknown dependency '{dep}' on task '{n.task_id}'")
                in_degree[n.task_id] += 1
                dependents[dep].append(n.task_id)

        queue = deque([tid for tid, deg in in_degree.items() if deg == 0])
        layers: list[list[str]] = []
        visited = 0

        while queue:
            layer_size = len(queue)
            current_layer: list[str] = []
            for _ in range(layer_size):
                tid = queue.popleft()
                current_layer.append(tid)
                visited += 1
                for child in dependents[tid]:
                    in_degree[child] -= 1
                    if in_degree[child] == 0:
                        queue.append(child)
            layers.append(current_layer)

        if visited != len(nodes):
            raise ValueError("Cycle detected in TaskDecomposer DAG")
        return layers


task_decomposer = TaskDecomposer()
