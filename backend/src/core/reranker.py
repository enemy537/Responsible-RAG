"""Second-stage re-ranking: a cross-encoder decides which retrieved chunks
actually answer the question.

The first stage (:class:`~src.core.retrievers.RelevanceRetriever`) fuses
cosine similarity and BM25 coverage, which only approximate relevance. A
cross-encoder reads the question and each chunk *together* and scores how
well the chunk answers it, in ``[0, 1]``. Every chunk at or above
``reranker_min_score`` is kept, best first: zero to N results, no cap.

The project's only reranker is :data:`RERANKER_MODEL`, run in-process on CPU
with fastembed (ONNX). Nothing leaves the server: no third-party API sees the
questions or the documents.

:class:`ThresholdReranker` implements LangChain's
:class:`~langchain_core.documents.compressor.BaseDocumentCompressor`, the
interface of its ``ContextualCompressionRetriever`` rerankers. LangChain's
own rerankers do not fit: ``CrossEncoderReranker`` only keeps a fixed
``top_n``, and ``FlashrankRerank`` cuts to ``top_n`` before thresholding.
"""

import logging
import math
from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from langchain_core.callbacks import Callbacks
from langchain_core.documents import Document
from langchain_core.documents.compressor import BaseDocumentCompressor

from src.core.config import Settings

logger = logging.getLogger(__name__)

#: The project's reranker. backend/Dockerfile bakes this model into the
#: image (its ``RERANKER_MODEL`` build arg must match; a test checks it).
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3-int8"

# Chunks scored per forward pass. Memory grows with the batch: fastembed's
# default (64) peaked at ~2.1 GB for 32 chunks, over the production backend's
# 2 GB limit; 8 holds the peak near 1.2 GB for any number of chunks.
_BATCH_SIZE = 8


@runtime_checkable
class CrossEncoder(Protocol):
    """Scores how relevant each text is to the query, in ``[0, 1]``."""

    def score(self, query: str, texts: list[str]) -> list[float]: ...


class FastEmbedCrossEncoder:
    """Adapter running :data:`RERANKER_MODEL` locally through fastembed."""

    def __init__(self, cache_dir: str | None = None) -> None:
        # Imported here: loading onnxruntime is only worth it when re-ranking is on.
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self._model = TextCrossEncoder(RERANKER_MODEL, cache_dir=cache_dir)

    def score(self, query: str, texts: list[str]) -> list[float]:
        # The model outputs logits; the sigmoid turns them into probabilities.
        logits = self._model.rerank(query, texts, batch_size=_BATCH_SIZE)
        return [_sigmoid(logit) for logit in logits]


def _sigmoid(logit: float) -> float:
    return 1.0 / (1.0 + math.exp(-logit))


class ThresholdReranker(BaseDocumentCompressor):
    """Keeps every document the cross-encoder scores at least ``min_score``,
    best first. An empty result is valid: nothing answers the question."""

    cross_encoder: CrossEncoder
    min_score: float

    model_config = {"arbitrary_types_allowed": True}

    def compress_documents(
        self,
        documents: Sequence[Document],
        query: str,
        callbacks: Callbacks | None = None,
    ) -> Sequence[Document]:
        if not documents:
            return []
        scores = self.cross_encoder.score(query, [doc.page_content for doc in documents])
        kept = sorted(
            (pair for pair in zip(documents, scores, strict=True) if pair[1] >= self.min_score),
            key=lambda pair: pair[1],
            reverse=True,
        )
        logger.debug(
            "Re-ranking kept %d of %d documents (top score %.3f).",
            len(kept), len(documents), max(scores),
        )
        return [doc for doc, _ in kept]


def create_reranker(settings: Settings) -> ThresholdReranker | None:
    """Load the reranker, or return ``None`` when re-ranking is turned off."""
    if not settings.reranker_enabled:
        return None
    logger.info(
        "Loading reranker %s (min_score=%.3f).", RERANKER_MODEL, settings.reranker_min_score
    )
    return ThresholdReranker(
        cross_encoder=FastEmbedCrossEncoder(settings.reranker_cache_dir or None),
        min_score=settings.reranker_min_score,
    )
