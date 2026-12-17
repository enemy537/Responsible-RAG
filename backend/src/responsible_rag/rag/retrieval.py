"""Two-stage retrieval: dense search, then a cross-encoder rerank.

1. Embed the query and take the ``rerank.candidates`` nearest chunks whose
   cosine similarity is at least ``retrieval_min_relevance``.
2. Rerank them and keep at most ``rerank.top_n`` that score at least
   ``rerank.min_score``.

An empty result is valid: callers then answer without retrieved context. If
the reranker is missing or fails, the first-stage order is used (top ``top_n``).
"""

import logging
from dataclasses import dataclass

from langchain_core.documents import Document

from responsible_rag.adapters.ports import Embedder, Reranker, VectorHit, VectorStore
from responsible_rag.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ScoredDocument:
    """A retrieved chunk and the score that decided its inclusion."""

    document: Document
    score: float  # rerank score, or cosine similarity when not reranked
    dense_score: float = 0.0  # cosine similarity from the first stage
    reranked: bool = False  # whether ``score`` is a rerank score


def _document(hit: VectorHit) -> Document:
    return Document(id=hit.id, page_content=hit.text, metadata=dict(hit.metadata))


class Retriever:
    def __init__(
        self,
        embedder: Embedder,
        store: VectorStore,
        reranker: Reranker | None,
        settings: Settings,
    ) -> None:
        self._embedder = embedder
        self._store = store
        self._reranker = reranker
        self._floor = settings.retrieval_min_relevance
        self._candidates = settings.rerank.candidates
        self._top_n = settings.rerank.top_n
        self._min_score = settings.rerank.min_score

    def retrieve(self, query: str) -> list[Document]:
        return [s.document for s in self.retrieve_scored(query)]

    def retrieve_scored(self, query: str) -> list[ScoredDocument]:
        return self.retrieve_with_stats(query)[0]

    def retrieve_with_stats(self, query: str) -> tuple[list[ScoredDocument], int]:
        """Scored documents plus how many first-stage hits were dropped (floor or rerank)."""
        hits = self._store.search("kb", self._embedder.embed_query(query), self._candidates)
        kept = self._select(query, hits)
        return kept, len(hits) - len(kept)

    def _select(self, query: str, hits: list[VectorHit]) -> list[ScoredDocument]:
        candidates = [h for h in hits if h.text.strip() and h.score >= self._floor]
        if not candidates:
            return []
        if self._reranker is not None:
            try:
                ranked = self._reranker.rerank(query, [h.text for h in candidates], self._top_n)
                return [
                    ScoredDocument(
                        _document(candidates[r.index]), r.score, candidates[r.index].score, True
                    )
                    for r in ranked[: self._top_n]
                    if r.score >= self._min_score
                ]
            except Exception:
                # Degrade, don't fail the chat: first-stage hits already passed the floor.
                logger.warning(
                    "Re-ranking failed; using %d first-stage documents.", len(candidates), exc_info=True
                )
        return [ScoredDocument(_document(h), h.score, h.score) for h in candidates[: self._top_n]]
