from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.middleware.auth import AuthenticatedUser, get_current_user
from backend.app.database.repositories import SynapseRepository
from backend.app.database.session import get_db
from backend.app.memory.long_term import long_term_memory
from backend.app.memory.procedural import procedural_memory
from backend.app.memory.semantic import semantic_memory
from backend.app.memory.short_term import short_term_memory

router = APIRouter(prefix="/api/memory", tags=["memory"])


class CreateMemoryRequest(BaseModel):
    layer: str = "long_term"
    category: str = "general"
    title: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
    retention_days: int | None = None
    approved_by_user: bool = True


class UpdateMemoryRequest(BaseModel):
    title: str | None = None
    content: str | None = None
    category: str | None = None
    retention_days: int | None = None
    excluded: bool | None = None


@router.get("")
async def list_memories(
    layer: str | None = None,
    category: str | None = None,
    q: str | None = None,
    include_excluded: bool = False,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    records = await repo.list_memories(
        user_id=current_user.id,
        layer=layer,
        category=category,
        query=q,
        include_excluded=include_excluded,
    )
    stm = await short_term_memory.get_recent_turns(current_user.id, limit=10)
    semantic_hits = await semantic_memory.search(q or "synapse", top_k=5) if q else []
    procedural = await procedural_memory.list_templates(session, current_user.id)

    return {
        "records": [
            {
                "id": r.id,
                "layer": r.layer,
                "category": r.category,
                "title": r.title,
                "content": r.content,
                "metadata": r.metadata_json,
                "retention_days": r.retention_days,
                "excluded": r.excluded,
                "approved_by_user": r.approved_by_user,
                "updated_at": r.updated_at.isoformat(),
            }
            for r in records
        ],
        "short_term": stm,
        "semantic_matches": semantic_hits,
        "procedural_templates": procedural,
    }


@router.post("")
async def create_memory(
    payload: CreateMemoryRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        rec = await long_term_memory.store(
            session=session,
            user_id=current_user.id,
            category=payload.category,
            title=payload.title,
            content=payload.content,
            metadata=payload.metadata,
            retention_days=payload.retention_days,
            approved_by_user=payload.approved_by_user,
            layer=payload.layer,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    await semantic_memory.index_document(rec.id, f"{rec.title}\n{rec.content}", {"category": rec.category, "title": rec.title})
    return {
        "id": rec.id,
        "layer": rec.layer,
        "category": rec.category,
        "title": rec.title,
        "content": rec.content,
        "retention_days": rec.retention_days,
        "excluded": rec.excluded,
        "created_at": rec.created_at.isoformat(),
    }


@router.put("/{memory_id}")
async def update_memory(
    memory_id: str,
    payload: UpdateMemoryRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rec = await long_term_memory.update_record(
        session=session,
        memory_id=memory_id,
        title=payload.title,
        content=payload.content,
        category=payload.category,
        retention_days=payload.retention_days,
        excluded=payload.excluded,
    )
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory record not found")
    if rec.excluded:
        await semantic_memory.delete(rec.id)
    else:
        await semantic_memory.index_document(rec.id, f"{rec.title}\n{rec.content}", {"category": rec.category, "title": rec.title})
    return {"ok": True, "id": rec.id, "excluded": rec.excluded, "title": rec.title}


@router.delete("/{memory_id}")
async def delete_memory(
    memory_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    repo = SynapseRepository(session)
    deleted = await repo.delete_memory(memory_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory record not found")
    await semantic_memory.delete(memory_id)
    return {"ok": True, "deleted": memory_id}
