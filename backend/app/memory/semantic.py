from __future__ import annotations

import hashlib
import math
import re
from typing import Any

from backend.app.core.config import get_settings


class SemanticMemory:
    """Vector semantic memory backed by ChromaDB with deterministic local embedding fallback."""

    def __init__(self) -> None:
        self._collection: Any = None
        self._fallback_docs: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _embed_text(text: str, dims: int = 128) -> list[float]:
        """Deterministic normalized bag-of-n-grams embedding for fast offline vector indexing."""
        vec = [0.0] * dims
        tokens = re.findall(r"[a-z0-9_]+", text.lower())
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % dims
            sign = 1.0 if (digest[2] & 1) == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def _get_chroma_collection(self) -> Any:
        if self._collection is not None:
            return self._collection if self._collection is not False else None

        settings = get_settings()
        try:
            import chromadb

            if settings.synapse_env == "production":
                client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
            else:
                # Try HTTP server first if configured non-localhost, else persistent local store
                client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
            self._collection = client.get_or_create_collection(name=settings.chroma_collection)
            return self._collection
        except Exception:
            self._collection = False
            return None

    async def index_document(self, doc_id: str, content: str, metadata: dict[str, Any] | None = None) -> None:
        meta = {k: str(v) for k, v in (metadata or {}).items()}
        vec = self._embed_text(content)
        self._fallback_docs[doc_id] = {"id": doc_id, "content": content, "metadata": meta, "embedding": vec}

        col = self._get_chroma_collection()
        if col is not None:
            try:
                col.upsert(ids=[doc_id], embeddings=[vec], documents=[content], metadatas=[meta])
            except Exception:
                pass

    async def search(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        q_vec = self._embed_text(query)
        col = self._get_chroma_collection()
        if col is not None:
            try:
                res = col.query(query_embeddings=[q_vec], n_results=top_k)
                ids = res.get("ids", [[]])[0]
                docs = res.get("documents", [[]])[0]
                metas = res.get("metadatas", [[]])[0]
                dists = res.get("distances", [[]])[0]
                out = []
                for idx, doc_id in enumerate(ids):
                    score = round(max(0.0, 1.0 - float(dists[idx] if idx < len(dists) else 0.5)), 4)
                    out.append({
                        "id": doc_id,
                        "content": docs[idx] if idx < len(docs) else "",
                        "metadata": metas[idx] if idx < len(metas) else {},
                        "score": score,
                    })
                if out:
                    return out
            except Exception:
                pass

        # Deterministic cosine similarity search over in-memory fallback store
        scored: list[tuple[float, dict[str, Any]]] = []
        for item in self._fallback_docs.values():
            sim = sum(a * b for a, b in zip(q_vec, item["embedding"]))
            scored.append((sim, item))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "id": item["id"],
                "content": item["content"],
                "metadata": item["metadata"],
                "score": round(max(0.0, float(score)), 4),
            }
            for score, item in scored[:top_k]
        ]

    async def delete(self, doc_id: str) -> None:
        self._fallback_docs.pop(doc_id, None)
        col = self._get_chroma_collection()
        if col is not None:
            try:
                col.delete(ids=[doc_id])
            except Exception:
                pass


semantic_memory = SemanticMemory()
