from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable


class PermissionScope(str, Enum):
    READ = "READ"
    WRITE = "WRITE"
    EXECUTE = "EXECUTE"
    ADMIN = "ADMIN"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class SecurityLockdownError(PermissionError):
    """Raised when global HALT ALL EXECUTION lockdown is active."""


class AuthorizationDeniedError(PermissionError):
    """Raised when caller lacks required permission scope."""


@dataclass
class ApprovalPolicy:
    auto_approve_low_risk: bool = True
    auto_approve_medium_risk: bool = False
    always_require_approval_actions: set[str] = field(
        default_factory=lambda: {
            "send_email",
            "send_message",
            "publish_content",
            "delete_file",
            "move_file",
            "financial_write",
            "modify_critical_record",
            "command_high",
            "revoke_integration",
        }
    )


@dataclass
class AuthorizationDecision:
    allowed: bool
    requires_approval: bool
    reason: str
    risk_level: RiskLevel
    required_scope: PermissionScope


@dataclass
class AgentPermissionBoundary:
    agent_id: str
    allowed_scopes: set[PermissionScope]
    allowed_tools: set[str]
    read_only: bool = False


class PermissionEngine:
    """Backend-authoritative permission enforcement and emergency halt gate."""

    def __init__(self, policy: ApprovalPolicy | None = None) -> None:
        self.policy = policy or ApprovalPolicy()
        self._halt_active: bool = False
        self._halt_reason: str | None = None
        self._halt_triggered_by: str | None = None
        self._agent_boundaries: dict[str, AgentPermissionBoundary] = {}

    @property
    def is_halted(self) -> bool:
        return self._halt_active

    @property
    def halt_status(self) -> dict[str, object]:
        return {
            "halted": self._halt_active,
            "reason": self._halt_reason,
            "triggered_by": self._halt_triggered_by,
        }

    def trigger_halt(self, reason: str, triggered_by: str) -> None:
        self._halt_active = True
        self._halt_reason = reason
        self._halt_triggered_by = triggered_by

    def clear_halt(self) -> None:
        self._halt_active = False
        self._halt_reason = None
        self._halt_triggered_by = None

    def register_agent_boundary(self, boundary: AgentPermissionBoundary) -> None:
        self._agent_boundaries[boundary.agent_id] = boundary

    def get_agent_boundary(self, agent_id: str) -> AgentPermissionBoundary | None:
        return self._agent_boundaries.get(agent_id)

    def update_agent_scopes(self, agent_id: str, scopes: Iterable[PermissionScope], read_only: bool | None = None) -> AgentPermissionBoundary:
        existing = self._agent_boundaries.get(agent_id)
        if not existing:
            boundary = AgentPermissionBoundary(agent_id=agent_id, allowed_scopes=set(scopes), allowed_tools=set(), read_only=bool(read_only))
            self._agent_boundaries[agent_id] = boundary
            return boundary
        existing.allowed_scopes = set(scopes)
        if read_only is not None:
            existing.read_only = read_only
        return existing

    def authorize(
        self,
        user_scopes: Iterable[str | PermissionScope],
        required_scope: PermissionScope,
        action_type: str,
        risk_level: RiskLevel,
        agent_id: str | None = None,
        tool_name: str | None = None,
        bypass_halt_for_recovery: bool = False,
    ) -> AuthorizationDecision:
        """Authoritatively evaluate scopes, lockdown state, agent boundary, and approval gates."""
        if self._halt_active and not bypass_halt_for_recovery:
            raise SecurityLockdownError(f"Global HALT ALL EXECUTION active: {self._halt_reason or 'Emergency halt'}")

        normalized_user_scopes = {
            s if isinstance(s, PermissionScope) else PermissionScope(str(s).upper())
            for s in user_scopes
        }

        has_scope = PermissionScope.ADMIN in normalized_user_scopes or required_scope in normalized_user_scopes
        if not has_scope:
            raise AuthorizationDeniedError(
                f"Insufficient scope: requires {required_scope.value}, caller holds {[s.value for s in normalized_user_scopes]}"
            )

        if agent_id and agent_id in self._agent_boundaries:
            boundary = self._agent_boundaries[agent_id]
            if boundary.read_only and required_scope != PermissionScope.READ:
                raise AuthorizationDeniedError(
                    f"Agent '{agent_id}' is strictly READ-ONLY; denied {required_scope.value} action '{action_type}'"
                )
            if PermissionScope.ADMIN not in boundary.allowed_scopes and required_scope not in boundary.allowed_scopes:
                raise AuthorizationDeniedError(
                    f"Agent '{agent_id}' lacks boundary scope {required_scope.value}"
                )
            if tool_name and boundary.allowed_tools and "*" not in boundary.allowed_tools and tool_name not in boundary.allowed_tools:
                raise AuthorizationDeniedError(
                    f"Tool '{tool_name}' is outside permission boundary for agent '{agent_id}'"
                )

        # Determine human approval requirement
        requires_approval = False
        reason = "Authorized by policy"

        if risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            requires_approval = True
            reason = f"Human approval mandatory for {risk_level.value}-risk action '{action_type}'"
        elif action_type in self.policy.always_require_approval_actions:
            requires_approval = True
            reason = f"Human approval mandatory for sensitive action '{action_type}'"
        elif risk_level == RiskLevel.MEDIUM and not self.policy.auto_approve_medium_risk:
            requires_approval = True
            reason = f"Human approval required for MEDIUM-risk action '{action_type}' under current policy"
        elif risk_level == RiskLevel.LOW and not self.policy.auto_approve_low_risk:
            requires_approval = True
            reason = "Auto-approval for LOW-risk actions is disabled"

        return AuthorizationDecision(
            allowed=True,
            requires_approval=requires_approval,
            reason=reason,
            risk_level=risk_level,
            required_scope=required_scope,
        )


permission_engine = PermissionEngine()
