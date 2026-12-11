from __future__ import annotations

import asyncio
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.base import AgentExecutionResult, BaseSynapseAgent
from backend.app.agents.calendar_agent import calendar_agent, register_calendar_tools
from backend.app.agents.communication_agent import communication_agent, register_communication_tools
from backend.app.agents.development_agent import development_agent, register_development_tools
from backend.app.agents.finance_agent import finance_agent, register_finance_tools
from backend.app.agents.memory_agent import memory_agent, register_memory_tools
from backend.app.agents.research_agent import register_research_tools, research_agent
from backend.app.agents.security_agent import register_security_tools, security_agent
from backend.app.agents.system_agent import register_system_tools, system_agent
from backend.app.core.event_bus import event_bus
from backend.app.core.permissions import SecurityLockdownError, permission_engine
from backend.app.core.security import prompt_guard
from backend.app.database.models import TaskRecord
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_session_factory
from backend.app.execution.verification import VerificationStatus
from backend.app.integrations.loader import register_builtin_plugins
from backend.app.intelligence.planner import execution_planner
from backend.app.intelligence.task_decomposer import TaskNode
from backend.app.memory.short_term import short_term_memory

_db_session_ctx: ContextVar[AsyncSession | None] = ContextVar("synapse_db_session", default=None)

AGENTS: dict[str, BaseSynapseAgent] = {
    "communication_agent": communication_agent,
    "calendar_agent": calendar_agent,
    "research_agent": research_agent,
    "development_agent": development_agent,
    "system_agent": system_agent,
    "memory_agent": memory_agent,
    "finance_agent": finance_agent,
    "security_agent": security_agent,
}


def bootstrap_agents_and_tools() -> None:
    """Register all built-in plugins and specialized agent tools once at startup."""
    register_builtin_plugins()
    register_communication_tools()
    register_calendar_tools()
    register_research_tools()
    register_development_tools()
    register_system_tools()
    register_memory_tools()
    register_finance_tools()
    register_security_tools()


class OrchestratorState(TypedDict, total=False):
    task_id: str
    objective: str
    user_id: str
    user_scopes: list[str]
    operating_mode: str
    preferred_provider: str | None
    preferred_model: str | None
    params: dict[str, Any]
    use_llm: bool
    interpretation: dict[str, Any]
    plan_dag: dict[str, Any]
    model_info: dict[str, Any]
    trace: list[dict[str, Any]]
    results: dict[str, Any]
    verification_status: str
    status: str
    approval_request_id: str | None
    paused_node_ids: list[str]
    result_summary: str


class SynapseOrchestrator:
    """Stateful LangGraph master orchestrator with parallel DAG execution and human approval interrupts."""

    def __init__(self) -> None:
        self._checkpointer = MemorySaver()
        self._graph = self._build_graph()
        self._active_asyncio_tasks: dict[str, asyncio.Task[Any]] = {}
        self._initialized = False

    def ensure_bootstrapped(self) -> None:
        if not self._initialized:
            bootstrap_agents_and_tools()
            self._initialized = True

    def _build_graph(self) -> Any:
        builder = StateGraph(OrchestratorState)
        builder.add_node("interpret", self._node_interpret)
        builder.add_node("execute_dag", self._node_execute_dag)
        builder.add_node("approval_gate", self._node_approval_gate)
        builder.add_node("synthesize", self._node_synthesize)

        builder.set_entry_point("interpret")
        builder.add_edge("interpret", "execute_dag")
        builder.add_conditional_edges(
            "execute_dag",
            self._route_after_execute,
            {
                "approval_gate": "approval_gate",
                "synthesize": "synthesize",
            },
        )
        builder.add_edge("approval_gate", "synthesize")
        builder.add_edge("synthesize", END)
        return builder.compile(checkpointer=self._checkpointer)

    @staticmethod
    def _route_after_execute(state: OrchestratorState) -> str:
        if state.get("approval_request_id"):
            return "approval_gate"
        return "synthesize"

    async def _get_session(self) -> tuple[AsyncSession, bool]:
        existing = _db_session_ctx.get()
        if existing is not None:
            return existing, False
        factory = get_session_factory()
        return factory(), True

    async def _node_interpret(self, state: OrchestratorState) -> dict[str, Any]:
        self.ensure_bootstrapped()
        objective = state["objective"]
        mode: Any = state.get("operating_mode", "HYBRID")
        parsed, dag, model_info = await execution_planner.build_plan(
            objective=objective,
            operating_mode=mode,
            preferred_provider=state.get("preferred_provider"),
            preferred_model=state.get("preferred_model"),
            use_llm=bool(state.get("use_llm", True)),
        )
        await event_bus.publish(
            channel="events",
            event_type="plan_generated",
            source="orchestrator",
            message=f"Planned {len(dag.nodes)} task node(s) across {len(dag.topological_layers)} layer(s)",
            payload={"task_id": state["task_id"], "intent": parsed.intent, "layers": dag.topological_layers},
        )
        return {
            "interpretation": parsed.model_dump(mode="json"),
            "plan_dag": dag.model_dump(mode="json"),
            "model_info": model_info,
            "trace": [],
            "results": {},
        }

    async def _execute_single_node(
        self,
        node_dict: dict[str, Any],
        state: OrchestratorState,
        approved_override: bool = False,
    ) -> tuple[dict[str, Any], AgentExecutionResult]:
        node = TaskNode.model_validate(node_dict)
        agent = AGENTS.get(node.agent_id, research_agent)
        session, should_close = await self._get_session()
        try:
            ctx = {
                "task_id": state["task_id"],
                "user_id": state["user_id"],
                "user_scopes": state.get("user_scopes", ["READ"]),
                "raw_objective": state["objective"],
                "entities": state.get("interpretation", {}).get("entities", {}),
                "params": state.get("params", {}),
                "approved_override": approved_override,
            }
            t0 = time.perf_counter()
            res = await agent.execute(node, ctx, session=session)
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            trace_entry = {
                "task_id": node.task_id,
                "agent_id": node.agent_id,
                "tools": node.required_tools,
                "status": res.status,
                "verification_status": res.verification_status.value,
                "summary": res.summary,
                "duration_ms": elapsed,
                "error": res.error,
            }
            return trace_entry, res
        finally:
            if should_close:
                await session.close()

    async def _node_execute_dag(self, state: OrchestratorState) -> dict[str, Any]:
        dag = state["plan_dag"]
        nodes_by_id = {n["task_id"]: n for n in dag.get("nodes", [])}
        layers: list[list[str]] = dag.get("topological_layers", [])
        trace = list(state.get("trace", []))
        results = dict(state.get("results", {}))
        approval_request_id: str | None = None
        paused_nodes: list[str] = []

        for layer in layers:
            if permission_engine.is_halted:
                return {
                    "trace": trace,
                    "results": results,
                    "status": "HALTED",
                    "verification_status": VerificationStatus.FAILED.value,
                    "result_summary": "Execution halted by global security lockdown.",
                }

            coros = [self._execute_single_node(nodes_by_id[nid], state) for nid in layer if nid in nodes_by_id]
            layer_outcomes = await asyncio.gather(*coros)
            for idx, (trace_entry, res) in enumerate(layer_outcomes):
                trace.append(trace_entry)
                results[layer[idx]] = res.output
                if res.verification_status == VerificationStatus.PENDING_APPROVAL and not approval_request_id:
                    approval_request_id = res.approval_request_id
                    paused_nodes.append(layer[idx])

            if approval_request_id:
                break

        return {
            "trace": trace,
            "results": results,
            "approval_request_id": approval_request_id,
            "paused_node_ids": paused_nodes,
        }

    async def _node_approval_gate(self, state: OrchestratorState) -> dict[str, Any]:
        approval_id = state.get("approval_request_id")
        decision = interrupt(
            {
                "approval_id": approval_id,
                "task_id": state["task_id"],
                "objective": state["objective"],
                "paused_nodes": state.get("paused_node_ids", []),
            }
        )
        approved = bool(isinstance(decision, dict) and decision.get("approved"))
        actor = decision.get("actor", "operator") if isinstance(decision, dict) else "operator"
        trace = list(state.get("trace", []))
        results = dict(state.get("results", {}))

        if not approved:
            trace.append(
                {
                    "task_id": "approval_gate",
                    "agent_id": "security_agent",
                    "tools": [],
                    "status": "REJECTED",
                    "verification_status": VerificationStatus.FAILED.value,
                    "summary": f"Operator '{actor}' rejected approval request {approval_id}",
                    "duration_ms": 0.0,
                }
            )
            return {
                "trace": trace,
                "results": results,
                "approval_request_id": None,
                "status": "FAILED",
                "verification_status": VerificationStatus.FAILED.value,
                "result_summary": f"Execution rejected by {actor} at human approval gate.",
            }

        # Re-run paused nodes with approved_override=True and replace superseded PENDING_APPROVAL trace entries
        dag = state["plan_dag"]
        nodes_by_id = {n["task_id"]: n for n in dag.get("nodes", [])}
        paused = state.get("paused_node_ids", [])
        paused_set = set(paused)
        trace = [
            t
            for t in trace
            if not (t.get("task_id") in paused_set and t.get("verification_status") == VerificationStatus.PENDING_APPROVAL.value)
        ]
        for nid in paused:
            if nid in nodes_by_id:
                trace_entry, res = await self._execute_single_node(nodes_by_id[nid], state, approved_override=True)
                trace.append(trace_entry)
                results[nid] = res.output

        return {
            "trace": trace,
            "results": results,
            "approval_request_id": None,
        }

    async def _node_synthesize(self, state: OrchestratorState) -> dict[str, Any]:
        if state.get("status") in {"HALTED", "FAILED"} and state.get("result_summary"):
            return {}

        trace = state.get("trace", [])
        statuses = [t.get("verification_status") for t in trace]
        if any(s == VerificationStatus.PENDING_APPROVAL.value for s in statuses):
            final_ver = VerificationStatus.PENDING_APPROVAL.value
            final_status = "AWAITING_APPROVAL"
        elif statuses and all(s == VerificationStatus.SUCCESS.value for s in statuses):
            final_ver = VerificationStatus.SUCCESS.value
            final_status = "COMPLETED"
        elif any(s in {VerificationStatus.SUCCESS.value, VerificationStatus.PARTIAL_SUCCESS.value} for s in statuses):
            final_ver = VerificationStatus.PARTIAL_SUCCESS.value
            final_status = "PARTIAL_SUCCESS"
        else:
            final_ver = VerificationStatus.FAILED.value if statuses else VerificationStatus.UNKNOWN.value
            final_status = "FAILED" if statuses else "COMPLETED"

        summaries: list[str] = []
        results = state.get("results", {})
        for node_id, node_out in results.items():
            if not isinstance(node_out, dict):
                continue
            for tool_name, payload in node_out.items():
                if not isinstance(payload, dict):
                    continue
                if tool_name == "system.launch_application" and payload.get("ok"):
                    app = payload.get("app", "application")
                    method = payload.get("launch_method", "process")
                    target_ref = payload.get("app_id") or payload.get("url") or payload.get("protocol") or payload.get("pid")
                    summaries.append(f"Launched '{app}' via {method} ({target_ref}).")
                elif tool_name == "system.diagnostics" and isinstance(payload.get("telemetry"), dict):
                    tel = payload["telemetry"]
                    summaries.append(
                        f"Host Telemetry ({tel.get('source', 'host')}): CPU {tel.get('cpu_percent', 0)}% | "
                        f"GPU {tel.get('gpu_percent', 0)}% | RAM {tel.get('ram_percent', 0)}% "
                        f"({tel.get('ram_used_gb', 0)}/{tel.get('ram_total_gb', 0)} GB) | "
                        f"Disk {tel.get('disk_percent', 0)}% | Model {tel.get('active_model', 'N/A')}"
                    )
                elif tool_name == "system.search_files" and "files" in payload:
                    files = payload.get("files", [])
                    names = ", ".join(str(f.get("name", "")) for f in files[:6])
                    summaries.append(f"Found {len(files)} local file(s){': ' + names if names else '.'}")
                elif tool_name == "research.synthesize" and payload.get("synthesis"):
                    summaries.append(str(payload["synthesis"]))
                elif tool_name == "communication.triage_inbox" and payload.get("summary"):
                    ch_list = ", ".join(f"{c['provider']}:{c['status']}" for c in payload.get("channels", []))
                    summaries.append(f"{payload['summary']} ({ch_list})")
                elif tool_name == "calendar.analyze_schedule":
                    if payload.get("events"):
                        summaries.append(f"Found {payload.get('events_count', 0)} upcoming calendar event(s).")
                    elif payload.get("message"):
                        summaries.append(str(payload["message"]))

        if not summaries:
            summaries = [f"[{t.get('agent_id')}] {t.get('summary')}" for t in trace]
        else:
            errors = [f"[{t.get('agent_id')}] {t.get('error')}" for t in trace if t.get("error")]
            summaries.extend(errors)

        result_summary = "\n".join(summaries) if summaries else f"Objective processed: {state['objective']}"

        return {
            "status": final_status,
            "verification_status": final_ver,
            "result_summary": result_summary,
        }

    async def run_objective(
        self,
        objective: str,
        user_id: str,
        user_scopes: list[str],
        operating_mode: str = "HYBRID",
        preferred_provider: str | None = None,
        preferred_model: str | None = None,
        params: dict[str, Any] | None = None,
        session: AsyncSession | None = None,
        use_llm: bool = True,
    ) -> dict[str, Any]:
        self.ensure_bootstrapped()

        if permission_engine.is_halted:
            raise SecurityLockdownError("System is in SECURITY LOCKDOWN (HALT ALL EXECUTION active)")

        session_obj = session
        close_after = False
        if session_obj is None:
            session_obj = get_session_factory()()
            close_after = True

        token = _db_session_ctx.set(session_obj)
        try:
            repo = SynapseRepository(session_obj)
            scan = prompt_guard.inspect_and_isolate(objective, source="assistant_message")
            if scan.is_suspicious:
                await repo.record_audit(
                    actor=user_id,
                    action="prompt_injection_detected",
                    resource="assistant_message",
                    scope_used="READ",
                    risk_level="HIGH",
                    outcome="SANITIZED",
                    details={"patterns": scan.detected_patterns, "score": scan.risk_score},
                    is_security_alert=True,
                )
                await event_bus.publish(
                    channel="events",
                    event_type="security_alert",
                    source="security_agent",
                    message=f"Prompt injection signature sanitized: {scan.detected_patterns}",
                    payload={"patterns": scan.detected_patterns, "score": scan.risk_score},
                    severity="WARNING",
                )

            task = await repo.create_task(
                TaskRecord(
                    user_id=user_id,
                    objective=scan.sanitized_text,
                    status="PROCESSING",
                    operating_mode=operating_mode,
                )
            )
            await short_term_memory.append_turn(user_id, "user", objective, {"task_id": task.id})

            config = {"configurable": {"thread_id": task.id}}
            initial: OrchestratorState = {
                "task_id": task.id,
                "objective": scan.sanitized_text,
                "user_id": user_id,
                "user_scopes": user_scopes,
                "operating_mode": operating_mode,
                "preferred_provider": preferred_provider,
                "preferred_model": preferred_model,
                "params": params or {},
                "use_llm": use_llm,
            }

            async def _invoke() -> dict[str, Any]:
                return await self._graph.ainvoke(initial, config=config)

            runner = asyncio.create_task(_invoke())
            self._active_asyncio_tasks[task.id] = runner
            try:
                final_state = await runner
            finally:
                self._active_asyncio_tasks.pop(task.id, None)

            interrupted = "__interrupt__" in final_state
            if interrupted:
                intr_val = final_state["__interrupt__"][0].value if final_state["__interrupt__"] else {}
                approval_id = intr_val.get("approval_id") or final_state.get("approval_request_id")
                task.status = "AWAITING_APPROVAL"
                task.verification_status = VerificationStatus.PENDING_APPROVAL.value
                task.result_summary = f"Paused at human approval gate (approval_id={approval_id})"
            else:
                approval_id = final_state.get("approval_request_id")
                task.status = str(final_state.get("status", "COMPLETED"))
                task.verification_status = str(final_state.get("verification_status", VerificationStatus.SUCCESS.value))
                task.result_summary = str(final_state.get("result_summary", ""))

            interp = final_state.get("interpretation", {})
            model_info = final_state.get("model_info", {})
            task.interpreted_intent = interp.get("intent")
            task.model_provider = model_info.get("provider")
            task.model_name = model_info.get("model_name")
            task.plan_dag = final_state.get("plan_dag", {})
            task.execution_trace = final_state.get("trace", [])
            await repo.update_task(task)
            await short_term_memory.append_turn(user_id, "assistant", task.result_summary or "", {"task_id": task.id, "status": task.status})

            await event_bus.publish(
                channel="events",
                event_type="task_updated",
                source="orchestrator",
                message=f"Task {task.id[:8]} -> {task.status} ({task.verification_status})",
                payload={"task_id": task.id, "status": task.status, "verification_status": task.verification_status},
            )

            return {
                "task_id": task.id,
                "objective": task.objective,
                "interpretation": interp,
                "plan_dag": task.plan_dag,
                "execution_trace": task.execution_trace,
                "results": final_state.get("results", {}),
                "status": task.status,
                "verification_status": task.verification_status,
                "result_summary": task.result_summary,
                "approval_request_id": approval_id,
                "model": model_info,
                "created_at": task.created_at.isoformat(),
            }
        finally:
            _db_session_ctx.reset(token)
            if close_after:
                await session_obj.close()

    async def resume_task(
        self,
        task_id: str,
        approved: bool,
        actor: str,
        session: AsyncSession,
    ) -> dict[str, Any]:
        self.ensure_bootstrapped()
        token = _db_session_ctx.set(session)
        try:
            config = {"configurable": {"thread_id": task_id}}
            final_state = await self._graph.ainvoke(
                Command(resume={"approved": approved, "actor": actor}),
                config=config,
            )
            repo = SynapseRepository(session)
            task = await repo.get_task(task_id)
            if task:
                task.status = str(final_state.get("status", "COMPLETED" if approved else "FAILED"))
                task.verification_status = str(final_state.get("verification_status", VerificationStatus.SUCCESS.value))
                task.execution_trace = final_state.get("trace", task.execution_trace)
                task.result_summary = str(final_state.get("result_summary", ""))
                await repo.update_task(task)
            return {
                "task_id": task_id,
                "objective": task.objective if task else final_state.get("objective", ""),
                "interpreted_intent": task.interpreted_intent if task else None,
                "interpretation": final_state.get("interpretation", {}),
                "plan_dag": final_state.get("plan_dag", task.plan_dag if task else {}),
                "status": final_state.get("status"),
                "verification_status": final_state.get("verification_status"),
                "execution_trace": final_state.get("trace", []),
                "result_summary": final_state.get("result_summary", ""),
                "results": final_state.get("results", {}),
                "model": final_state.get("model_info", {}),
                "created_at": task.created_at.isoformat() if task else datetime.now(timezone.utc).isoformat(),
            }
        finally:
            _db_session_ctx.reset(token)

    async def halt_all_execution(self, actor: str, reason: str, session: AsyncSession) -> dict[str, Any]:
        """Emergency global stop: activate lockdown, cancel active LangGraph runs, stop active agents."""
        permission_engine.trigger_halt(reason=reason, triggered_by=actor)

        cancelled_tasks: list[str] = []
        for tid, handle in list(self._active_asyncio_tasks.items()):
            if not handle.done():
                handle.cancel()
                cancelled_tasks.append(tid)

        for agent in AGENTS.values():
            await agent.set_state("STOPPED", "Halted by emergency HALT ALL EXECUTION", session=session)

        repo = SynapseRepository(session)
        for t in await repo.list_tasks(limit=50):
            if t.status in {"PROCESSING", "AWAITING_APPROVAL"}:
                t.status = "HALTED"
                t.verification_status = VerificationStatus.FAILED.value
                t.error_message = f"Halted by {actor}: {reason}"
        await session.commit()

        await repo.record_audit(
            actor=actor,
            action="HALT_ALL_EXECUTION",
            resource="global_orchestrator",
            scope_used="ADMIN",
            risk_level="CRITICAL",
            outcome="LOCKDOWN_ACTIVE",
            details={"reason": reason, "cancelled_tasks": cancelled_tasks},
            is_security_alert=True,
        )
        await event_bus.publish(
            channel="system",
            event_type="security_lockdown",
            source=actor,
            message=f"HALT ALL EXECUTION triggered by {actor}: {reason}",
            payload={"cancelled_tasks": cancelled_tasks, "timestamp": datetime.now(timezone.utc).isoformat()},
            severity="CRITICAL",
        )
        return {
            "halted": True,
            "reason": reason,
            "triggered_by": actor,
            "cancelled_tasks": cancelled_tasks,
        }


orchestrator = SynapseOrchestrator()
