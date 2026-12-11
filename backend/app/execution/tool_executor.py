from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.event_bus import event_bus
from backend.app.core.permissions import (
    AuthorizationDeniedError,
    PermissionScope,
    RiskLevel,
    SecurityLockdownError,
    permission_engine,
)
from backend.app.database.models import ApprovalRequest
from backend.app.database.repositories import SynapseRepository
from backend.app.execution.tool_registry import ToolSpec, tool_registry
from backend.app.execution.verification import VerificationResult, VerificationStatus, verification_engine


@dataclass
class ToolExecutionOutput:
    tool_name: str
    status: VerificationStatus
    verification: VerificationResult
    data: dict[str, Any] = field(default_factory=dict)
    approval_request_id: str | None = None
    error: str | None = None


class ToolExecutor:
    """Enforces permissions, human approval gates, tool execution, verification, and audit logging."""

    async def execute_tool(
        self,
        tool_name: str,
        tool_input: dict[str, Any],
        user_id: str,
        user_scopes: list[str],
        agent_id: str,
        task_id: str | None = None,
        session: AsyncSession | None = None,
        approved_override: bool = False,
    ) -> ToolExecutionOutput:
        spec: ToolSpec | None = tool_registry.get(tool_name)
        if not spec:
            ver = VerificationResult(
                status=VerificationStatus.FAILED,
                verified=False,
                checks=[f"Tool '{tool_name}' not found in registry"],
                summary=f"Unknown tool: {tool_name}",
            )
            return ToolExecutionOutput(tool_name=tool_name, status=VerificationStatus.FAILED, verification=ver, error=ver.summary)

        repo = SynapseRepository(session) if session else None

        try:
            decision = permission_engine.authorize(
                user_scopes=user_scopes,
                required_scope=spec.required_scope,
                action_type=spec.action_type,
                risk_level=spec.risk_level,
                agent_id=agent_id,
                tool_name=tool_name,
            )
        except (SecurityLockdownError, AuthorizationDeniedError) as exc:
            if repo:
                await repo.record_audit(
                    actor=agent_id,
                    action=f"tool:{tool_name}",
                    resource=str(tool_input.get("target", "")),
                    scope_used=spec.required_scope.value,
                    risk_level=spec.risk_level.value,
                    outcome="BLOCKED",
                    details={"error": str(exc)},
                    is_security_alert=True,
                )
            await event_bus.publish(
                channel="events",
                event_type="security_blocked",
                source=agent_id,
                message=f"Blocked {tool_name}: {exc}",
                payload={"tool": tool_name, "error": str(exc)},
                severity="CRITICAL" if isinstance(exc, SecurityLockdownError) else "WARNING",
            )
            ver = VerificationResult(
                status=VerificationStatus.FAILED,
                verified=False,
                checks=[str(exc)],
                summary=str(exc),
            )
            return ToolExecutionOutput(tool_name=tool_name, status=VerificationStatus.FAILED, verification=ver, error=str(exc))

        # Check human approval gate
        if decision.requires_approval and not approved_override:
            approval_id: str | None = None
            if repo:
                req = await repo.create_approval(
                    ApprovalRequest(
                        task_id=task_id,
                        user_id=user_id,
                        agent_id=agent_id,
                        action_type=spec.action_type,
                        tool_name=tool_name,
                        risk_level=spec.risk_level.value,
                        description=f"{agent_id} requested approval to run '{tool_name}' ({decision.reason})",
                        payload={"tool_input": tool_input},
                        status="PENDING",
                    )
                )
                approval_id = req.id
                await repo.record_audit(
                    actor=agent_id,
                    action=f"approval_requested:{tool_name}",
                    resource=approval_id,
                    scope_used=spec.required_scope.value,
                    risk_level=spec.risk_level.value,
                    outcome="PENDING_APPROVAL",
                    details={"reason": decision.reason},
                )
            await event_bus.publish(
                channel="events",
                event_type="approval_required",
                source=agent_id,
                message=f"Approval required for {tool_name} ({spec.risk_level.value})",
                payload={"approval_id": approval_id, "tool": tool_name, "task_id": task_id, "risk_level": spec.risk_level.value},
                severity="WARNING",
            )
            ver = VerificationResult(
                status=VerificationStatus.PENDING_APPROVAL,
                verified=False,
                checks=[decision.reason],
                summary=f"Paused awaiting human approval ({approval_id or 'ephemeral'})",
            )
            return ToolExecutionOutput(
                tool_name=tool_name,
                status=VerificationStatus.PENDING_APPROVAL,
                verification=ver,
                data={"approval_id": approval_id, "tool_input": tool_input},
                approval_request_id=approval_id,
            )

        # Execute tool handler
        try:
            raw_output = await spec.handler(tool_input)
        except Exception as exc:
            ver = VerificationResult(
                status=VerificationStatus.FAILED,
                verified=False,
                checks=[f"Handler exception: {exc}"],
                summary=f"Tool execution failed: {exc}",
            )
            if repo:
                await repo.record_audit(
                    actor=agent_id,
                    action=f"tool:{tool_name}",
                    scope_used=spec.required_scope.value,
                    risk_level=spec.risk_level.value,
                    outcome="FAILED",
                    details={"error": str(exc)},
                )
            return ToolExecutionOutput(tool_name=tool_name, status=VerificationStatus.FAILED, verification=ver, error=str(exc))

        verification = await verification_engine.verify(spec, tool_input, raw_output)
        if repo:
            await repo.record_audit(
                actor=agent_id,
                action=f"tool:{tool_name}",
                resource=str(tool_input.get("target", "")),
                scope_used=spec.required_scope.value,
                risk_level=spec.risk_level.value,
                outcome=verification.status.value,
                details={"checks": verification.checks},
            )
        await event_bus.publish(
            channel="agents",
            event_type="tool_verified",
            source=agent_id,
            message=f"{tool_name} -> {verification.status.value}",
            payload={"tool": tool_name, "verification": verification.status.value, "summary": verification.summary},
            severity="INFO" if verification.verified else "WARNING",
        )
        return ToolExecutionOutput(
            tool_name=tool_name,
            status=verification.status,
            verification=verification,
            data=raw_output,
        )


tool_executor = ToolExecutor()
