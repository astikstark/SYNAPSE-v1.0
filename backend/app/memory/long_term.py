from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.database.models import MemoryRecord
from backend.app.database.repositories import SynapseRepository

ALLOWED_LONG_TERM_CATEGORIES = {
    "preferences",
    "projects",
    "people",
    "work_history",
    "recurring_tasks",
    "general",
}


class LongTermMemory:
    """PostgreSQL/SQLAlchemy long-term personal knowledge with explicit user control."""

    @staticmethod
    def is_path_excluded(path_or_source: str | None) -> bool:
        if not path_or_source:
            return False
        settings = get_settings()
        lowered = path_or_source.lower()
        return any(ex.lower() in lowered for ex in settings.excluded_memory_paths)

    async def store(
        self,
        session: AsyncSession,
        user_id: str,
        category: str,
        title: str,
        content: str,
        metadata: dict[str, Any] | None = None,
        retention_days: int | None = None,
        approved_by_user: bool = False,
        layer: str = "long_term",
    ) -> MemoryRecord:
        if not approved_by_user:
            raise PermissionError("Long-term memory persistence requires explicit user approval or rule confirmation")
        source_path = (metadata or {}).get("source_path")
        if self.is_path_excluded(source_path):
            raise PermissionError(f"Path '{source_path}' is excluded from persistent memory storage")
        norm_category = category if category in ALLOWED_LONG_TERM_CATEGORIES else "general"
        repo = SynapseRepository(session)
        record = MemoryRecord(
            user_id=user_id,
            layer=layer,
            category=norm_category,
            title=title,
            content=content,
            metadata_json=metadata or {},
            retention_days=retention_days,
            excluded=False,
            approved_by_user=True,
        )
        return await repo.create_memory(record)

    async def update_record(
        self,
        session: AsyncSession,
        memory_id: str,
        title: str | None = None,
        content: str | None = None,
        category: str | None = None,
        retention_days: int | None = None,
        excluded: bool | None = None,
    ) -> MemoryRecord | None:
        repo = SynapseRepository(session)
        record = await repo.get_memory(memory_id)
        if not record:
            return None
        if title is not None:
            record.title = title
        if content is not None:
            record.content = content
        if category is not None:
            record.category = category
        if retention_days is not None:
            record.retention_days = retention_days
        if excluded is not None:
            record.excluded = excluded
        await session.commit()
        await session.refresh(record)
        return record


long_term_memory = LongTermMemory()
