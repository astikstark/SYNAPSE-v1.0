# SYNAPSE v1.0 Architecture & Zero-Trust Security

## 1. Hybrid Intelligence & LangGraph Orchestration

```mermaid
flowchart LR
    U[User Objective / Voice] --> PG[PromptSecurityGuard]
    PG --> NLU[NLUEngine + ModelRouter]
    NLU --> DAG[TaskDecomposer DAG]
    DAG --> LG[LangGraph StateGraph]
    LG --> PE{PermissionEngine}
    PE -->|LOW Risk| EXEC[ToolExecutor + VerificationEngine]
    PE -->|HIGH / Sensitive| GATE[Human Approval Interrupt]
    GATE -->|Approved| EXEC
    GATE -->|Rejected| REJ[Audit & Abort]
    PE -->|HALT Active| LOCK[423 Security Lockdown]
    EXEC --> OUT[Verified Result Synthesis]
```

## 2. Zero-Trust Permission Boundaries
- Scopes enforced authoritatively in `backend/app/core/permissions.py`: `READ`, `WRITE`, `EXECUTE`, `ADMIN`.
- `FinanceAgent` operates strictly `READ`-only (`read_only=True`) unless an explicit `ADMIN` permission update is committed.
- Global emergency **`HALT ALL EXECUTION`** (`POST /api/security/halt`) triggers `permission_engine.trigger_halt()`, cancels active asyncio/LangGraph runs, sets active agents to `STOPPED`, and records a critical `AuditTrail` alert.

## 3. Windows Local Agent Risk Tiers
- `LOW` (`dir`, `whoami`, `systeminfo`, `git status`): permitted read-only telemetry.
- `MEDIUM` (`mkdir`, package ops, app launch): approval-gated by policy.
- `HIGH` (`Remove-Item`, `del`, `reg`, `shutdown`, `taskkill`, encoded PowerShell): **strictly blocked without explicit human approval**.
