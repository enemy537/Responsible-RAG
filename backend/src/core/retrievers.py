"""Hybrid retrieval that returns only documents that are actually relevant.

Every candidate is scored on two absolute scales in [0, 1]:

* ``dense``: cosine similarity between the query and the chunk, and
* ``keyword``: BM25 coverage, the share of the best BM25 score a chunk could
  reach for this query (so a query with no known terms scores 0, not 1).

``relevance = wv * dense + wb * keyword`` with the weights normalised to sum
to 1. A document is kept when ``relevance >= retrieval_min_relevance``.

The result is "0 to n": **every document that clears the bar, possibly
none, with no maximum**. An empty result is a valid outcome; callers then
answer without retrieved context.

Because the fusion is linear, the bar translates exactly into a cosine
cutoff that Qdrant applies server-side (``score_threshold``): a chunk with
keyword score ``kw`` can only pass with ``cosine >= (floor - wb * kw) / wv``.
So the search is exhaustive without a candidate ``k``: chunks with no keyword
match come from one thresholded dense query, and every keyword match is
scored by id. Rank fusion (RRF, as in LangChain's ``EnsembleRetriever`` or
Qdrant hybrid mode) cannot do this, because its scores are ranks, not
relevance.
"""

import logging
import re
from dataclasses import dataclass
from math import log

import numpy as np
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from src.core.config import Settings
from src.core.vector_store import KnowledgeBase

logger = logging.getLogger(__name__)

_TOKEN = re.compile(r"\w+")

# Qdrant and Python can round the same cosine differently; widening the
# server-side cutoff by this much means only the exact check below decides.
_THRESHOLD_SLACK = 1e-6


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens, ignoring punctuation."""
    return _TOKEN.findall(text.lower())


@dataclass(frozen=True, slots=True)
class ScoredDocument:
    """A document plus the scores that decided its inclusion."""

    document: Document
    relevance: float
    dense: float
    keyword: float


class _KeywordIndex:
    """BM25 index over a snapshot of the corpus."""

    def __init__(self, documents: list[Document]) -> None:
        # KnowledgeBase always sets ids (the Qdrant point id).
        self._ids: list[str] = [str(d.id) for d in documents]
        # BM25Okapi divides by zero on an empty corpus.
        self._bm25 = (
            BM25Okapi([tokenize(d.page_content) for d in documents])
            if documents
            else None
        )

    def search(self, tokens: list[str]) -> dict[str, float]:
        """Return ``{doc_id: coverage}`` for every chunk matching *tokens*."""
        bm25 = self._bm25
        if bm25 is None or not tokens:
            return {}
        unseen_idf = log((bm25.corpus_size + 0.5) / 0.5)
        # Terms common to most chunks have a zero or negative (epsilon-floored)
        # idf and cannot add to a score, so they add nothing to the ceiling.
        ceiling = (bm25.k1 + 1) * sum(
            max(bm25.idf.get(t, unseen_idf), 0.0) for t in tokens
        )
        if ceiling <= 0:
            return {}
        scores = bm25.get_scores(tokens)
        return {
            self._ids[i]: min(1.0, float(scores[i]) / ceiling)
            for i in np.flatnonzero(scores > 0)
        }


class RelevanceRetriever:
    """Retrieves every relevant document for a query (possibly none)."""

    def __init__(self, knowledge_base: KnowledgeBase, settings: Settings) -> None:
        self._knowledge_base = knowledge_base
        self._min_relevance = settings.retrieval_min_relevance
        total = settings.vec_weight + settings.bm25_weight
        self._dense_weight = settings.vec_weight / total
        self._keyword_weight = settings.bm25_weight / total
        self._index_state: tuple[_KeywordIndex, int] | None = None

    def retrieve(self, query: str) -> list[Document]:
        """Return the relevant documents for *query* (possibly none)."""
        return [hit.document for hit in self.retrieve_scored(query)]

    def retrieve_scored(self, query: str) -> list[ScoredDocument]:
        """Return relevant documents with the scores that qualified them."""
        tokens = list(dict.fromkeys(tokenize(query)))
        index, corpus_size = self._keyword_index()
        keyword = index.search(tokens)
        hits = self._knowledge_base.dense_search(
            query,
            min_score=self._cosine_needed(0.0),
            # The threshold, not the limit, decides; the limit only has to
            # be large enough to never cut off a chunk that clears it.
            limit=max(corpus_size, 1),
            include_ids=list(keyword),
            include_min_score=self._cosine_needed(max(keyword.values(), default=0.0)),
        )

        results: list[ScoredDocument] = []
        for document, cosine in hits:
            dense = min(max(cosine, 0.0), 1.0)
            kw = keyword.get(document.id, 0.0)
            relevance = self._dense_weight * dense + self._keyword_weight * kw
            if relevance >= self._min_relevance:
                results.append(ScoredDocument(document, relevance, dense, kw))

        results.sort(key=lambda hit: hit.relevance, reverse=True)
        logger.debug(
            "Retrieved %d relevant documents (top relevance %.3f).",
            len(results),
            results[0].relevance if results else 0.0,
        )
        return results

    def _cosine_needed(self, keyword: float) -> float:
        """Lowest cosine with which a chunk of this *keyword* score can pass."""
        needed = (self._min_relevance - self._keyword_weight * keyword) / self._dense_weight
        return needed - _THRESHOLD_SLACK

    def _keyword_index(self) -> tuple[_KeywordIndex, int]:
        """Return the BM25 index and the corpus size, rebuilding the index
        when the size changed."""
        count = self._knowledge_base.count_documents()
        state = self._index_state
        if state is None or state[1] != count:
            index = _KeywordIndex(self._knowledge_base.get_all_documents())
            state = self._index_state = (index, count)
        return state
