from __future__ import annotations

from typing import Any, Literal

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.orchestrator import orchestrator
from backend.app.api.middleware.auth import AuthenticatedUser, get_current_user
from backend.app.core.config import get_settings
from backend.app.core.permissions import SecurityLockdownError
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_db
from backend.app.documents.comparator import document_comparator
from backend.app.documents.parser import document_parser
from backend.app.intelligence.model_router import model_router
from backend.app.research.engine import research_engine

router = APIRouter(tags=["assistant_intelligence"])


class AssistantMessageRequest(BaseModel):
    objective: str = Field(..., min_length=1)
    operating_mode: Literal["CLOUD", "LOCAL", "HYBRID"] | None = None
    preferred_provider: str | None = None
    preferred_model: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    use_llm: bool = True


class OperatingModeRequest(BaseModel):
    mode: Literal["CLOUD", "LOCAL", "HYBRID"]


class ResearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    include_web: bool = False


@router.post("/api/assistant/message")
async def assistant_message(
    payload: AssistantMessageRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        mode = payload.operating_mode or model_router.get_operating_mode()
        result = await orchestrator.run_objective(
            objective=payload.objective,
            user_id=current_user.id,
            user_scopes=current_user.scopes,
            operating_mode=mode,
            preferred_provider=payload.preferred_provider,
            preferred_model=payload.preferred_model,
            params=payload.params,
            session=session,
            use_llm=payload.use_llm,
        )
        return result
    except SecurityLockdownError as exc:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail=str(exc)) from exc


@router.post("/api/assistant/mode")
async def set_operating_mode(
    payload: OperatingModeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, str]:
    model_router.set_operating_mode(payload.mode)
    return {"operating_mode": model_router.get_operating_mode(), "updated_by": current_user.username}


@router.post("/api/assistant/voice")
async def assistant_voice(
    transcript: str | None = Form(default=None),
    operating_mode: str = Form(default="HYBRID"),
    audio: UploadFile | None = File(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Process voice audio via local_agent STT or text transcript, enforcing full permission gates."""
    resolved_text = (transcript or "").strip()
    stt_meta: dict[str, Any] = {"source": "transcript"}

    if audio is not None and not resolved_text:
        audio_bytes = await audio.read()
        settings = get_settings()
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"{settings.local_agent_url}/voice/transcribe",
                    files={"file": (audio.filename or "voice.wav", audio_bytes, audio.content_type or "audio/wav")},
                    headers={"X-Synapse-Agent-Token": settings.local_agent_token},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    resolved_text = data.get("transcript", "").strip()
                    stt_meta = data
        except Exception as exc:
            stt_meta = {"source": "fallback", "error": str(exc)}

    if not resolved_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No spoken transcript extracted; provide transcript or live Whisper-capable local_agent audio",
        )

    try:
        result = await orchestrator.run_objective(
            objective=resolved_text,
            user_id=current_user.id,
            user_scopes=current_user.scopes,
            operating_mode=operating_mode if operating_mode in {"CLOUD", "LOCAL", "HYBRID"} else "HYBRID",
            session=session,
            use_llm=True,
        )
        return {"voice": stt_meta, **result}
    except SecurityLockdownError as exc:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail=str(exc)) from exc


@router.get("/api/assistant/history")
async def assistant_history(
    limit: int = 30,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    tasks = await repo.list_tasks(user_id=current_user.id, limit=limit)
    return {
        "history": [
            {
                "task_id": t.id,
                "objective": t.objective,
                "interpreted_intent": t.interpreted_intent,
                "status": t.status,
                "operating_mode": t.operating_mode,
                "model_provider": t.model_provider,
                "model_name": t.model_name,
                "plan_dag": t.plan_dag,
                "execution_trace": t.execution_trace,
                "verification_status": t.verification_status,
                "result_summary": t.result_summary,
                "created_at": t.created_at.isoformat(),
            }
            for t in tasks
        ]
    }


@router.post("/api/intelligence/research")
async def intelligence_research(
    payload: ResearchRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    return await research_engine.research(query=payload.query, include_web=payload.include_web)


@router.post("/api/intelligence/documents/parse")
async def parse_uploaded_document(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    content = await file.read()
    parsed = document_parser.parse_bytes(file.filename or "document.txt", content)
    return {
        "filename": parsed.filename,
        "format": parsed.format,
        "full_text": parsed.full_text,
        "sections": [{"label": s.label, "text": s.text} for s in parsed.sections],
        "tables": parsed.tables,
        "metadata": parsed.metadata,
    }


@router.post("/api/intelligence/documents/compare")
async def compare_uploaded_documents(
    baseline: UploadFile = File(...),
    target: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    doc_a = document_parser.parse_bytes(baseline.filename or "baseline.txt", await baseline.read())
    doc_b = document_parser.parse_bytes(target.filename or "target.txt", await target.read())
    diff = document_comparator.compare(doc_a, doc_b)
    return {
        "baseline": diff.baseline_name,
        "target": diff.target_name,
        "similarity_ratio": diff.similarity_ratio,
        "common_statements": diff.common_statements,
        "additions": diff.additions,
        "removals": diff.removals,
        "contradictions": diff.contradictions,
    }
