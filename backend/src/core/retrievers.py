"""Hybrid retrieval that returns only documents that are actually relevant.

Every candidate is scored on two absolute scales in [0, 1]:

* ``dense``: cosine similarity between the query and the chunk, and
* ``keyword``: BM25 coverage, the share of the best BM25 score a chunk could
  reach for this query (so a query with no known terms scores 0, not 1).

``relevance = wv * dense + wb * keyword`` with the weights normalised to sum
to 1. A document is kept when ``relevance >= retrieval_min_relevance``.

The result is "up to n": **however many documents clear the bar (possibly
none), never more than ``retrieval_max_docs``**. An empty result is a valid
outcome; callers then answer without retrieved context.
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
        self._ids = [d.id for d in documents]
        # BM25Okapi divides by zero on an empty corpus.
        self._bm25 = (
            BM25Okapi([tokenize(d.page_content) for d in documents])
            if documents
            else None
        )

    def search(self, tokens: list[str], k: int) -> dict[str, float]:
        """Return ``{doc_id: coverage}`` for the top *k* chunks matching *tokens*."""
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
        top = np.argsort(scores)[::-1][:k]
        return {
            self._ids[i]: min(1.0, float(scores[i]) / ceiling)
            for i in top
            if scores[i] > 0
        }


class RelevanceRetriever:
    """Retrieves up to ``max_docs`` relevant documents for a query."""

    def __init__(self, knowledge_base: KnowledgeBase, settings: Settings) -> None:
        self._knowledge_base = knowledge_base
        self._candidate_k = settings.retrieval_candidate_k
        self._min_relevance = settings.retrieval_min_relevance
        self._max_docs = settings.retrieval_max_docs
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
        keyword = self._keyword_index().search(tokens, self._candidate_k)
        hits = self._knowledge_base.dense_search(
            query, self._candidate_k, include_ids=list(keyword)
        )

        results: list[ScoredDocument] = []
        for document, cosine in hits:
            dense = min(max(cosine, 0.0), 1.0)
            kw = keyword.get(document.id, 0.0)
            relevance = self._dense_weight * dense + self._keyword_weight * kw
            if relevance >= self._min_relevance:
                results.append(ScoredDocument(document, relevance, dense, kw))

        results.sort(key=lambda hit: hit.relevance, reverse=True)
        results = results[: self._max_docs]
        logger.debug(
            "Retrieved %d relevant documents (top relevance %.3f).",
            len(results),
            results[0].relevance if results else 0.0,
        )
        return results

    def _keyword_index(self) -> _KeywordIndex:
        """Return the BM25 index, rebuilding it when the corpus size changed."""
        count = self._knowledge_base.count_documents()
        state = self._index_state
        if state is None or state[1] != count:
            index = _KeywordIndex(self._knowledge_base.get_all_documents())
            state = self._index_state = (index, count)
        return state[0]
