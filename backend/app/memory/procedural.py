from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database.models import MemoryRecord
from backend.app.database.repositories import SynapseRepository


class ProceduralMemory:
    """Stores and retrieves reusable verified workflow templates."""

    BUILTIN_TEMPLATES: list[dict[str, Any]] = [
        {
            "id": "proc-daily-briefing",
            "title": "Morning Intelligence Briefing",
            "description": "Triage unread priority emails, inspect calendar conflicts, and check local system health.",
            "steps": ["communication.triage_inbox", "calendar.analyze_schedule", "system.diagnostics"],
            "trigger_type": "cron",
        },
        {
            "id": "proc-downloads-tidy",
            "title": "Approved Downloads Organizer",
            "description": "Scan Downloads folder, categorize documents/installers/archives, and request approval before moving.",
            "steps": ["system.search_files", "system.organize_files"],
            "trigger_type": "filesystem",
        },
        {
            "id": "proc-dev-workspace",
            "title": "Development Workspace Launch",
            "description": "Inspect active GitHub PRs, open VS Code workspace, and start focus telemetry mode.",
            "steps": ["dev.inspect_repo", "system.launch_application"],
            "trigger_type": "manual",
        },
    ]

    async def save_template(
        self,
        session: AsyncSession,
        user_id: str,
        title: str,
        steps: list[str],
        description: str = "",
    ) -> MemoryRecord:
        repo = SynapseRepository(session)
        rec = MemoryRecord(
            user_id=user_id,
            layer="procedural",
            category="workflow_template",
            title=title,
            content=description or f"Workflow steps: {' -> '.join(steps)}",
            metadata_json={"steps": steps},
            approved_by_user=True,
        )
        return await repo.create_memory(rec)

    async def list_templates(self, session: AsyncSession, user_id: str) -> list[dict[str, Any]]:
        repo = SynapseRepository(session)
        custom = await repo.list_memories(user_id=user_id, layer="procedural")
        results = list(self.BUILTIN_TEMPLATES)
        for m in custom:
            results.append(
                {
                    "id": m.id,
                    "title": m.title,
                    "description": m.content,
                    "steps": m.metadata_json.get("steps", []),
                    "trigger_type": "custom",
                }
            )
        return results


procedural_memory = ProceduralMemory()
