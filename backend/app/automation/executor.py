from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from celery import Celery

from backend.app.core.config import get_settings
from backend.app.core.event_bus import event_bus
from backend.app.core.permissions import SecurityLockdownError, permission_engine
from backend.app.database.models import AutomationExecutionLog
from backend.app.database.session import get_session_factory
from backend.app.execution.tool_executor import tool_executor
from backend.app.execution.verification import VerificationStatus

settings = get_settings()

celery_app = Celery(
    "synapse_automation",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "synapse-evaluate-cron-workflows": {
            "task": "synapse.automation.tick",
            "schedule": 60.0,
        }
    },
)


@celery_app.task(name="synapse.automation.tick")
def automation_tick_task() -> dict[str, Any]:
    return {"status": "tick_ok", "timestamp": datetime.now(timezone.utc).isoformat()}


async def execute_workflow_dag(
    workflow_id: str,
    user_id: str,
    user_scopes: list[str],
    trigger_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute TRIGGER -> CONDITION -> ACTION -> VERIFICATION -> RESULT pipeline."""
    if permission_engine.is_halted:
        raise SecurityLockdownError("Cannot execute automation: global HALT ALL EXECUTION active")

    factory = get_session_factory()
    async with factory() as session:
        from backend.app.database.repositories import SynapseRepository

        repo = SynapseRepository(session)
        wf = await repo.get_workflow(workflow_id)
        if not wf:
            raise ValueError(f"Workflow {workflow_id} not found")
        if not wf.enabled:
            return {"workflow_id": workflow_id, "status": "DISABLED", "steps": []}

        steps_log: list[dict[str, Any]] = []
        nodes = wf.dag_definition.get("nodes", [])
        final_status = "SUCCESS"
        ver_status = VerificationStatus.SUCCESS.value

        for node in nodes:
            if permission_engine.is_halted:
                final_status = "HALTED"
                ver_status = VerificationStatus.FAILED.value
                steps_log.append({"node": node.get("id"), "status": "HALTED"})
                break

            node_type = node.get("data", {}).get("nodeType", "api_operation")
            config = node.get("data", {}).get("config", {})
            step_entry: dict[str, Any] = {"node_id": node.get("id"), "node_type": node_type}

            if node_type == "api_operation":
                tool_name = config.get("tool", "system.diagnostics")
                out = await tool_executor.execute_tool(
                    tool_name=tool_name,
                    tool_input=trigger_payload or {},
                    user_id=user_id,
                    user_scopes=user_scopes,
                    agent_id="system_agent",
                    session=session,
                )
                step_entry["status"] = out.status.value
                step_entry["summary"] = out.verification.summary
                if out.status == VerificationStatus.PENDING_APPROVAL:
                    final_status = "AWAITING_APPROVAL"
                    ver_status = VerificationStatus.PENDING_APPROVAL.value
                elif out.status == VerificationStatus.FAILED:
                    final_status = "FAILED"
                    ver_status = VerificationStatus.FAILED.value
            elif node_type == "human_approval":
                step_entry["status"] = "GATE_CHECKED"
            else:
                step_entry["status"] = "COMPLETED"

            steps_log.append(step_entry)

        wf.last_run_at = datetime.now(timezone.utc)
        wf.last_status = final_status
        log = AutomationExecutionLog(
            workflow_id=wf.id,
            status=final_status,
            trigger_payload=trigger_payload or {},
            steps_log=steps_log,
            verification_status=ver_status,
            finished_at=datetime.now(timezone.utc),
        )
        await repo.log_workflow_execution(log)
        await event_bus.publish(
            channel="events",
            event_type="automation_executed",
            source="automation_engine",
            message=f"Workflow '{wf.name}' finished with status {final_status}",
            payload={"workflow_id": wf.id, "status": final_status},
        )
        return {"workflow_id": wf.id, "status": final_status, "verification_status": ver_status, "steps": steps_log}
