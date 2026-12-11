from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import hash_password
from backend.app.database.models import (
    AgentStateRecord,
    ApprovalRequest,
    AuditTrail,
    AutomationExecutionLog,
    AutomationWorkflow,
    MemoryRecord,
    OAuthCredential,
    TaskRecord,
    TelemetrySnapshot,
    User,
    UserSession,
)


class SynapseRepository:
    """Async repository encapsulating database operations across SYNAPSE entities."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # --- Users & Sessions ---
    async def get_user_by_username(self, username: str) -> User | None:
        res = await self.session.execute(select(User).where(User.username == username))
        return res.scalar_one_or_none()

    async def get_user_by_id(self, user_id: str) -> User | None:
        res = await self.session.execute(select(User).where(User.id == user_id))
        return res.scalar_one_or_none()

    async def ensure_bootstrap_user(self, username: str, email: str, password: str) -> User:
        existing = await self.get_user_by_username(username)
        if existing:
            return existing
        user = User(
            username=username,
            email=email,
            hashed_password=hash_password(password),
            role="operator",
            scopes=["READ", "WRITE", "EXECUTE", "ADMIN"],
            is_active=True,
        )
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def create_session(self, user_id: str, jti: str, expires_at: datetime) -> UserSession:
        sess = UserSession(user_id=user_id, jti=jti, expires_at=expires_at, revoked=False)
        self.session.add(sess)
        await self.session.commit()
        await self.session.refresh(sess)
        return sess

    async def revoke_session(self, jti: str) -> None:
        res = await self.session.execute(select(UserSession).where(UserSession.jti == jti))
        sess = res.scalar_one_or_none()
        if sess:
            sess.revoked = True
            await self.session.commit()

    async def list_active_sessions(self, user_id: str) -> list[UserSession]:
        res = await self.session.execute(
            select(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked == False)  # noqa: E712
            .order_by(desc(UserSession.created_at))
        )
        return list(res.scalars().all())

    # --- Tasks ---
    async def create_task(self, task: TaskRecord) -> TaskRecord:
        self.session.add(task)
        await self.session.commit()
        await self.session.refresh(task)
        return task

    async def update_task(self, task: TaskRecord) -> TaskRecord:
        task.updated_at = datetime.now(timezone.utc)
        await self.session.commit()
        await self.session.refresh(task)
        return task

    async def get_task(self, task_id: str) -> TaskRecord | None:
        res = await self.session.execute(select(TaskRecord).where(TaskRecord.id == task_id))
        return res.scalar_one_or_none()

    async def list_tasks(self, user_id: str | None = None, limit: int = 50) -> list[TaskRecord]:
        stmt = select(TaskRecord).order_by(desc(TaskRecord.created_at)).limit(limit)
        if user_id:
            stmt = stmt.where(TaskRecord.user_id == user_id)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    # --- Approvals ---
    async def create_approval(self, req: ApprovalRequest) -> ApprovalRequest:
        self.session.add(req)
        await self.session.commit()
        await self.session.refresh(req)
        return req

    async def get_approval(self, approval_id: str) -> ApprovalRequest | None:
        res = await self.session.execute(select(ApprovalRequest).where(ApprovalRequest.id == approval_id))
        return res.scalar_one_or_none()

    async def list_approvals(self, status: str | None = None, limit: int = 100) -> list[ApprovalRequest]:
        stmt = select(ApprovalRequest).order_by(desc(ApprovalRequest.created_at)).limit(limit)
        if status:
            stmt = stmt.where(ApprovalRequest.status == status)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def decide_approval(self, approval_id: str, status: str, actor: str, note: str | None = None) -> ApprovalRequest | None:
        req = await self.get_approval(approval_id)
        if not req:
            return None
        req.status = status
        req.decision_by = actor
        req.decision_note = note
        req.decided_at = datetime.now(timezone.utc)
        await self.session.commit()
        await self.session.refresh(req)
        return req

    # --- Integrations / Credentials ---
    async def get_credential(self, user_id: str, provider: str) -> OAuthCredential | None:
        res = await self.session.execute(
            select(OAuthCredential).where(OAuthCredential.user_id == user_id, OAuthCredential.provider == provider)
        )
        return res.scalar_one_or_none()

    async def upsert_credential(
        self,
        user_id: str,
        provider: str,
        status: str,
        encrypted_tokens: str | None,
        scopes: list[str],
        account_label: str | None = None,
    ) -> OAuthCredential:
        cred = await self.get_credential(user_id, provider)
        if cred:
            cred.status = status
            cred.encrypted_tokens = encrypted_tokens
            cred.scopes = scopes
            cred.account_label = account_label
            cred.last_sync_at = datetime.now(timezone.utc)
        else:
            cred = OAuthCredential(
                user_id=user_id,
                provider=provider,
                status=status,
                encrypted_tokens=encrypted_tokens,
                scopes=scopes,
                account_label=account_label,
                last_sync_at=datetime.now(timezone.utc),
            )
            self.session.add(cred)
        await self.session.commit()
        await self.session.refresh(cred)
        return cred

    async def list_credentials(self, user_id: str) -> list[OAuthCredential]:
        res = await self.session.execute(select(OAuthCredential).where(OAuthCredential.user_id == user_id))
        return list(res.scalars().all())

    async def delete_credential(self, user_id: str, provider: str) -> bool:
        cred = await self.get_credential(user_id, provider)
        if not cred:
            return False
        await self.session.delete(cred)
        await self.session.commit()
        return True

    # --- Memory ---
    async def create_memory(self, mem: MemoryRecord) -> MemoryRecord:
        self.session.add(mem)
        await self.session.commit()
        await self.session.refresh(mem)
        return mem

    async def get_memory(self, memory_id: str) -> MemoryRecord | None:
        res = await self.session.execute(select(MemoryRecord).where(MemoryRecord.id == memory_id))
        return res.scalar_one_or_none()

    async def list_memories(
        self,
        user_id: str,
        layer: str | None = None,
        category: str | None = None,
        query: str | None = None,
        include_excluded: bool = False,
    ) -> list[MemoryRecord]:
        stmt = select(MemoryRecord).where(MemoryRecord.user_id == user_id).order_by(desc(MemoryRecord.updated_at))
        if layer:
            stmt = stmt.where(MemoryRecord.layer == layer)
        if category:
            stmt = stmt.where(MemoryRecord.category == category)
        if not include_excluded:
            stmt = stmt.where(MemoryRecord.excluded == False)  # noqa: E712
        res = await self.session.execute(stmt)
        items = list(res.scalars().all())
        if query:
            q = query.lower()
            items = [m for m in items if q in m.title.lower() or q in m.content.lower() or q in m.category.lower()]
        return items

    async def delete_memory(self, memory_id: str) -> bool:
        mem = await self.get_memory(memory_id)
        if not mem:
            return False
        await self.session.delete(mem)
        await self.session.commit()
        return True

    # --- Automations ---
    async def create_workflow(self, wf: AutomationWorkflow) -> AutomationWorkflow:
        self.session.add(wf)
        await self.session.commit()
        await self.session.refresh(wf)
        return wf

    async def get_workflow(self, workflow_id: str) -> AutomationWorkflow | None:
        res = await self.session.execute(select(AutomationWorkflow).where(AutomationWorkflow.id == workflow_id))
        return res.scalar_one_or_none()

    async def list_workflows(self, user_id: str | None = None) -> list[AutomationWorkflow]:
        stmt = select(AutomationWorkflow).order_by(desc(AutomationWorkflow.updated_at))
        if user_id:
            stmt = stmt.where(AutomationWorkflow.user_id == user_id)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def delete_workflow(self, workflow_id: str) -> bool:
        wf = await self.get_workflow(workflow_id)
        if not wf:
            return False
        await self.session.delete(wf)
        await self.session.commit()
        return True

    async def log_workflow_execution(self, log: AutomationExecutionLog) -> AutomationExecutionLog:
        self.session.add(log)
        await self.session.commit()
        await self.session.refresh(log)
        return log

    # --- Audit & Telemetry ---
    async def record_audit(
        self,
        actor: str,
        action: str,
        resource: str = "",
        scope_used: str = "READ",
        risk_level: str = "LOW",
        outcome: str = "SUCCESS",
        details: dict[str, Any] | None = None,
        is_security_alert: bool = False,
    ) -> AuditTrail:
        entry = AuditTrail(
            actor=actor,
            action=action,
            resource=resource,
            scope_used=scope_used,
            risk_level=risk_level,
            outcome=outcome,
            details=details or {},
            is_security_alert=is_security_alert,
        )
        self.session.add(entry)
        await self.session.commit()
        await self.session.refresh(entry)
        return entry

    async def list_audit_trails(self, limit: int = 100, security_alerts_only: bool = False) -> list[AuditTrail]:
        stmt = select(AuditTrail).order_by(desc(AuditTrail.created_at)).limit(limit)
        if security_alerts_only:
            stmt = stmt.where(AuditTrail.is_security_alert == True)  # noqa: E712
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def record_telemetry(self, snap: TelemetrySnapshot) -> TelemetrySnapshot:
        self.session.add(snap)
        await self.session.commit()
        await self.session.refresh(snap)
        return snap

    async def list_telemetry(self, limit: int = 60) -> list[TelemetrySnapshot]:
        res = await self.session.execute(
            select(TelemetrySnapshot).order_by(desc(TelemetrySnapshot.created_at)).limit(limit)
        )
        return list(reversed(list(res.scalars().all())))

    # --- Agents ---
    async def upsert_agent_state(self, record: AgentStateRecord) -> AgentStateRecord:
        existing = await self.session.get(AgentStateRecord, record.id)
        if existing:
            existing.name = record.name
            existing.role = record.role
            existing.status = record.status
            existing.current_objective = record.current_objective
            existing.assigned_tools = record.assigned_tools
            existing.allowed_scopes = record.allowed_scopes
            existing.read_only = record.read_only
            existing.last_output = record.last_output
            existing.last_error = record.last_error
            existing.duration_ms = record.duration_ms
        else:
            self.session.add(record)
        await self.session.commit()
        return existing or record

    async def list_agent_states(self) -> list[AgentStateRecord]:
        res = await self.session.execute(select(AgentStateRecord).order_by(AgentStateRecord.id))
        return list(res.scalars().all())
