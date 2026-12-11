from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database.repositories import SynapseRepository
from backend.app.memory.procedural import procedural_memory
from backend.app.memory.semantic import semantic_memory
from backend.app.memory.short_term import short_term_memory


class HybridMemoryRetriever:
    """Unified query interface across Short-Term, Long-Term, Semantic, and Procedural layers."""

    async def retrieve_context(
        self,
        session: AsyncSession,
        user_id: str,
        query: str,
        session_key: str = "default",
        top_k: int = 5,
    ) -> dict[str, Any]:
        repo = SynapseRepository(session)
        short_term = await short_term_memory.get_recent_turns(session_key, limit=6)
        long_term_records = await repo.list_memories(user_id=user_id, query=query)
        semantic_hits = await semantic_memory.search(query, top_k=top_k)
        procedures = await procedural_memory.list_templates(session, user_id)

        return {
            "short_term": short_term,
            "long_term": [
                {
                    "id": r.id,
                    "category": r.category,
                    "title": r.title,
                    "content": r.content,
                    "updated_at": r.updated_at.isoformat(),
                }
                for r in long_term_records[:top_k]
            ],
            "semantic": semantic_hits,
            "procedural": [p for p in procedures if any(w in p["title"].lower() or w in p["description"].lower() for w in query.lower().split())][:top_k],
        }


hybrid_retriever = HybridMemoryRetriever()
