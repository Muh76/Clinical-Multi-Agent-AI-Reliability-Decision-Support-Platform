from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from clinical_ai_retrieval.context import RetrievalContext
from clinical_ai_retrieval.observability import QdrantSearchMetadata
from clinical_ai_retrieval.schemas import RetrievalBackend, RetrievalResult


@dataclass(frozen=True, slots=True)
class RetrieverOutput:
    candidates: list[RetrievalResult]
    backend: RetrievalBackend
    dense_result_count: int = 0
    bm25_result_count: int = 0
    retrieval_latency_ms: float = 0.0
    qdrant_metadata: QdrantSearchMetadata | None = None


class Retriever(Protocol):
    async def retrieve_candidates(self, context: RetrievalContext) -> RetrieverOutput:
        """Return candidate retrieval results for downstream packaging."""
