from __future__ import annotations

from typing import Any

import httpx

from backend.app.core.security import prompt_guard
from backend.app.intelligence.model_router import ModelRequest, model_router
from backend.app.memory.semantic import semantic_memory
from backend.app.research.knowledge_graph import knowledge_graph_builder


class ResearchEngine:
    """Multi-source research engine combining semantic memory, web lookup, sanitization, and KG extraction."""

    async def web_lookup(self, query: str) -> list[dict[str, Any]]:
        """Query Wikipedia / DuckDuckGo instant answers when online; wrap external data in prompt boundaries."""
        results: list[dict[str, Any]] = []
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": query,
                        "format": "json",
                        "srlimit": 3,
                    },
                    headers={"User-Agent": "SYNAPSE/1.0"},
                )
                if resp.status_code == 200:
                    for item in resp.json().get("query", {}).get("search", []):
                        snippet = prompt_guard.inspect_and_isolate(
                            item.get("snippet", ""),
                            source="wikipedia",
                        )
                        results.append(
                            {
                                "title": item.get("title", ""),
                                "snippet": snippet.sanitized_text,
                                "source": f"https://en.wikipedia.org/wiki/{item.get('title', '').replace(' ', '_')}",
                                "confidence": 0.88,
                                "suspicious_injection": snippet.is_suspicious,
                            }
                        )
        except Exception:
            pass
        return results

    async def research(self, query: str, include_web: bool = True) -> dict[str, Any]:
        semantic_hits = await semantic_memory.search(query, top_k=4)
        web_hits = await self.web_lookup(query) if include_web else []

        sources: list[dict[str, Any]] = []
        for hit in semantic_hits:
            sources.append(
                {
                    "title": hit.get("metadata", {}).get("title", hit["id"]),
                    "excerpt": hit["content"][:280],
                    "source": "Semantic Memory",
                    "confidence": max(0.5, float(hit.get("score", 0.7))),
                    "verified": True,
                }
            )
        for wh in web_hits:
            sources.append(
                {
                    "title": wh["title"],
                    "excerpt": wh["snippet"],
                    "source": wh["source"],
                    "confidence": wh["confidence"],
                    "verified": True,
                }
            )

        synthesis = ""
        model_meta: dict[str, Any] = {"provider": "synthesis-fallback", "model_name": "deterministic", "is_local": True}
        context_text = "\n".join(f"- [{s['source']}] {s['title']}: {s['excerpt']}" for s in sources)
        try:
            prompt_text = (
                f"User Request / Research Objective: {query}\n"
                + (f"Retrieved Context:\n{context_text}\n\n" if context_text else "")
                + "Provide a direct, accurate, concise answer."
            )
            resp = await model_router.generate(
                ModelRequest(
                    prompt=prompt_text,
                    complexity="medium",
                    max_tokens=700,
                )
            )
            synthesis = resp.text
            model_meta = {"provider": resp.provider, "model_name": resp.model_name, "is_local": resp.is_local, "latency_ms": resp.latency_ms}
        except Exception:
            synthesis = (
                f"Synthesized {len(sources)} source(s) for '{query}'. "
                + ("Top source: " + sources[0]["title"] if sources else "Local LLM offline and no matching documents in semantic memory.")
            )

        verified_facts = [
            {
                "entity": s["title"][:42],
                "relation": "verified_source",
                "confidence": s["confidence"],
                "citation": s["source"],
                "category": "Verified Source",
            }
            for s in sources[:4]
        ] or [
            {
                "entity": f"Query: {query[:36]}",
                "relation": "indexed_query",
                "confidence": 0.9,
                "citation": "SYNAPSE Core",
                "category": "Query Anchor",
            }
        ]

        hypotheses = [
            {"entity": f"Next Action: Deepen {query[:24]}", "relation": "recommended_follow_up", "confidence": 0.64},
            {"entity": "Potential cross-workflow trigger", "relation": "automation_hypothesis", "confidence": 0.55},
        ]
        kg = knowledge_graph_builder.build_from_findings(query, verified_facts, hypotheses)

        return {
            "query": query,
            "synthesis": synthesis,
            "sources": sources,
            "knowledge_graph": {"nodes": kg.nodes, "edges": kg.edges},
            "model": model_meta,
        }


research_engine = ResearchEngine()
