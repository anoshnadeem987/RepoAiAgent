from __future__ import annotations

from typing import Any, Dict, List

from .embeddings import embed_text
from .vector_store import query_points_for_repo


def retrieve_context(question: str, repo: str | None, limit: int = 100) -> List[Dict[str, Any]]:
    """RAG retrieval over the vector store. Each item has 'content' for LLM context."""
    query_vector = embed_text(question)
    scored = query_points_for_repo(query_vector, repo=repo, limit=limit)

    contexts: List[Dict[str, Any]] = []
    for p in scored:
        payload = p.payload or {}
        text = payload.get("content") or payload.get("text") or ""
        contexts.append(
            {
                "score": p.score,
                "repo": payload.get("repo"),
                "type": payload.get("type"),
                "source": payload.get("source"),
                "content": text,
            }
        )
    return contexts

