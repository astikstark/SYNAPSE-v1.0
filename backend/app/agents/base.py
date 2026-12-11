from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.event_bus import event_bus
from backend.app.core.permissions import AgentPermissionBoundary, PermissionScope, permission_engine
from backend.app.database.models import AgentStateRecord
from backend.app.database.repositories import SynapseRepository
from backend.app.execution.tool_executor import ToolExecutionOutput, tool_executor
from backend.app.execution.verification import VerificationStatus
from backend.app.intelligence.task_decomposer import TaskNode


@dataclass
class AgentExecutionResult:
    agent_id: str
    status: str
    summary: str
    output: dict[str, Any] = field(default_factory=dict)
    verification_status: VerificationStatus = VerificationStatus.SUCCESS
    tool_outputs: list[ToolExecutionOutput] = field(default_factory=list)
    approval_request_id: str | None = None
    error: str | None = None
    duration_ms: float = 0.0


class BaseSynapseAgent:
    """Base class for all specialized SYNAPSE domain agents."""

    agent_id: str
    name: str
    role: str
    assigned_tools: list[str]
    allowed_scopes: set[PermissionScope]
    read_only: bool = False

    def __init__(self) -> None:
        self.status: str = "IDLE"
        self.current_objective: str | None = None
        self.last_output: str | None = None
        self.last_error: str | None = None
        self.last_duration_ms: float = 0.0
        permission_engine.register_agent_boundary(
            AgentPermissionBoundary(
                agent_id=self.agent_id,
                allowed_scopes=set(self.allowed_scopes),
                allowed_tools=set(self.assigned_tools),
                read_only=self.read_only,
            )
        )

    def to_status_dict(self) -> dict[str, Any]:
        boundary = permission_engine.get_agent_boundary(self.agent_id)
        scopes = sorted(s.value for s in (boundary.allowed_scopes if boundary else self.allowed_scopes))
        read_only = boundary.read_only if boundary else self.read_only
        return {
            "id": self.agent_id,
            "name": self.name,
            "role": self.role,
            "status": self.status,
            "current_objective": self.current_objective,
            "assigned_tools": list(self.assigned_tools),
            "allowed_scopes": scopes,
            "read_only": read_only,
            "last_output": self.last_output,
            "last_error": self.last_error,
            "duration_ms": self.last_duration_ms,
        }

    async def set_state(self, status: str, objective: str | None = None, session: AsyncSession | None = None) -> None:
        self.status = status
        self.current_objective = objective
        if session:
            repo = SynapseRepository(session)
            await repo.upsert_agent_state(
                AgentStateRecord(
                    id=self.agent_id,
                    name=self.name,
                    role=self.role,
                    status=self.status,
                    current_objective=self.current_objective,
                    assigned_tools=list(self.assigned_tools),
                    allowed_scopes=sorted(s.value for s in self.allowed_scopes),
                    read_only=self.read_only,
                    last_output=self.last_output,
                    last_error=self.last_error,
                    duration_ms=self.last_duration_ms,
                )
            )
        await event_bus.publish(
            channel="agents",
            event_type="agent_state_changed",
            source=self.agent_id,
            message=f"{self.name} -> {status}",
            payload=self.to_status_dict(),
        )

    async def build_tool_input(self, tool_name: str, node: TaskNode, context: dict[str, Any]) -> dict[str, Any]:
        return {
            "objective": node.objective,
            "raw_objective": context.get("raw_objective", node.objective),
            "user_id": context.get("user_id", ""),
            "target": context.get("target", ""),
            "params": context.get("params", {}),
        }

    async def execute(
        self,
        node: TaskNode,
        context: dict[str, Any],
        session: AsyncSession | None = None,
    ) -> AgentExecutionResult:
        if self.status == "PAUSED":
            return AgentExecutionResult(
                agent_id=self.agent_id,
                status="PAUSED",
                summary=f"{self.name} is currently PAUSED by operator",
                verification_status=VerificationStatus.UNKNOWN,
            )

        t0 = time.perf_counter()
        await self.set_state("ACTIVE", node.objective, session=session)
        outputs: list[ToolExecutionOutput] = []
        merged_data: dict[str, Any] = {}
        final_ver = VerificationStatus.SUCCESS
        approval_id: str | None = None

        try:
            for tool_name in node.required_tools:
                tool_input = await self.build_tool_input(tool_name, node, context)
                out = await tool_executor.execute_tool(
                    tool_name=tool_name,
                    tool_input=tool_input,
                    user_id=str(context.get("user_id", "operator")),
                    user_scopes=list(context.get("user_scopes", ["READ"])),
                    agent_id=self.agent_id,
                    task_id=context.get("task_id"),
                    session=session,
                    approved_override=bool(context.get("approved_override", False)),
                )
                outputs.append(out)
                merged_data[tool_name] = out.data

                if out.status == VerificationStatus.PENDING_APPROVAL:
                    final_ver = VerificationStatus.PENDING_APPROVAL
                    approval_id = out.approval_request_id
                    break
                if out.status == VerificationStatus.FAILED:
                    final_ver = VerificationStatus.FAILED
                    self.last_error = out.error or out.verification.summary
                elif out.status == VerificationStatus.PARTIAL_SUCCESS and final_ver == VerificationStatus.SUCCESS:
                    final_ver = VerificationStatus.PARTIAL_SUCCESS

            self.last_duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            summary = " | ".join(o.verification.summary for o in outputs) or f"{self.name} completed"
            self.last_output = summary
            next_status = "AWAITING_APPROVAL" if final_ver == VerificationStatus.PENDING_APPROVAL else ("ERROR" if final_ver == VerificationStatus.FAILED else "IDLE")
            await self.set_state(next_status, None if next_status == "IDLE" else node.objective, session=session)
            return AgentExecutionResult(
                agent_id=self.agent_id,
                status=next_status,
                summary=summary,
                output=merged_data,
                verification_status=final_ver,
                tool_outputs=outputs,
                approval_request_id=approval_id,
                error=self.last_error if final_ver == VerificationStatus.FAILED else None,
                duration_ms=self.last_duration_ms,
            )
        except Exception as exc:
            self.last_duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self.last_error = str(exc)
            await self.set_state("ERROR", node.objective, session=session)
            return AgentExecutionResult(
                agent_id=self.agent_id,
                status="ERROR",
                summary=f"{self.name} error: {exc}",
                verification_status=VerificationStatus.FAILED,
                error=str(exc),
                duration_ms=self.last_duration_ms,
            )
