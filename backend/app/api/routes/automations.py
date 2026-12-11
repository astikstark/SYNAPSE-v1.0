from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.middleware.auth import AuthenticatedUser, get_current_user
from backend.app.automation.executor import execute_workflow_dag
from backend.app.automation.workflows import compile_natural_language_workflow
from backend.app.core.permissions import SecurityLockdownError
from backend.app.database.models import AutomationWorkflow
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_db

router = APIRouter(prefix="/api/automations", tags=["automations"])


class CreateAutomationRequest(BaseModel):
    name: str = Field(..., min_length=1)
    description: str = ""
    natural_language_spec: str | None = None
    trigger_type: str = "manual"
    trigger_config: dict[str, Any] = Field(default_factory=dict)
    dag_definition: dict[str, Any] | None = None
    enabled: bool = True
    max_timeout_seconds: int = 120
    retry_count: int = 1


class UpdateAutomationRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    trigger_type: str | None = None
    trigger_config: dict[str, Any] | None = None
    dag_definition: dict[str, Any] | None = None
    enabled: bool | None = None
    max_timeout_seconds: int | None = None
    retry_count: int | None = None


class CompileNLRequest(BaseModel):
    name: str = "Generated Workflow"
    natural_language_spec: str = Field(..., min_length=3)


def _serialize_workflow(wf: AutomationWorkflow) -> dict[str, Any]:
    return {
        "id": wf.id,
        "name": wf.name,
        "description": wf.description,
        "natural_language_spec": wf.natural_language_spec,
        "trigger_type": wf.trigger_type,
        "trigger_config": wf.trigger_config,
        "dag_definition": wf.dag_definition,
        "enabled": wf.enabled,
        "max_timeout_seconds": wf.max_timeout_seconds,
        "retry_count": wf.retry_count,
        "last_run_at": wf.last_run_at.isoformat() if wf.last_run_at else None,
        "last_status": wf.last_status,
        "created_at": wf.created_at.isoformat(),
    }


@router.get("")
async def list_automations(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    wfs = await repo.list_workflows(user_id=current_user.id)
    return {"automations": [_serialize_workflow(w) for w in wfs]}


@router.post("/compile")
async def compile_nl_preview(
    payload: CompileNLRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    compiled = compile_natural_language_workflow(payload.name, payload.natural_language_spec)
    return {"name": payload.name, **compiled}


@router.post("")
async def create_automation(
    payload: CreateAutomationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    dag = payload.dag_definition
    trigger_type = payload.trigger_type
    if not dag and payload.natural_language_spec:
        compiled = compile_natural_language_workflow(payload.name, payload.natural_language_spec)
        dag = {"nodes": compiled["nodes"], "edges": compiled["edges"]}
        trigger_type = compiled["trigger_type"]
    elif not dag:
        compiled = compile_natural_language_workflow(payload.name, payload.description or payload.name)
        dag = {"nodes": compiled["nodes"], "edges": compiled["edges"]}

    repo = SynapseRepository(session)
    wf = await repo.create_workflow(
        AutomationWorkflow(
            user_id=current_user.id,
            name=payload.name,
            description=payload.description,
            natural_language_spec=payload.natural_language_spec,
            trigger_type=trigger_type,
            trigger_config=payload.trigger_config,
            dag_definition=dag,
            enabled=payload.enabled,
            max_timeout_seconds=payload.max_timeout_seconds,
            retry_count=payload.retry_count,
        )
    )
    return _serialize_workflow(wf)


@router.put("/{workflow_id}")
async def update_automation(
    workflow_id: str,
    payload: UpdateAutomationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    wf = await repo.get_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")

    if payload.name is not None:
        wf.name = payload.name
    if payload.description is not None:
        wf.description = payload.description
    if payload.trigger_type is not None:
        wf.trigger_type = payload.trigger_type
    if payload.trigger_config is not None:
        wf.trigger_config = payload.trigger_config
    if payload.dag_definition is not None:
        wf.dag_definition = payload.dag_definition
    if payload.enabled is not None:
        wf.enabled = payload.enabled
    if payload.max_timeout_seconds is not None:
        wf.max_timeout_seconds = payload.max_timeout_seconds
    if payload.retry_count is not None:
        wf.retry_count = payload.retry_count

    await session.commit()
    await session.refresh(wf)
    return _serialize_workflow(wf)


@router.delete("/{workflow_id}")
async def delete_automation(
    workflow_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    ok = await repo.delete_workflow(workflow_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")
    return {"ok": True, "deleted": workflow_id}


@router.post("/{workflow_id}/run")
async def run_automation(
    workflow_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return await execute_workflow_dag(workflow_id, current_user.id, current_user.scopes)
    except SecurityLockdownError as exc:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
