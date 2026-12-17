"""Local reranker: llama.cpp server ``/v1/rerank`` (bge-reranker-v2-m3)."""

from __future__ import annotations

import math

import httpx

from responsible_rag.adapters.ports import RerankResult
from responsible_rag.config import Settings


def _probabilities(scores: list[float]) -> list[float]:
    # llama.cpp returns raw logits for bge-reranker; squash them onto 0..1 like Bedrock's scores.
    return [1.0 / (1.0 + math.exp(-max(min(s, 50.0), -50.0))) for s in scores]


class LlamaCppReranker:
    def __init__(self, cfg: Settings, client: httpx.Client | None = None) -> None:
        self._model = cfg.rerank.model
        self._client = client or httpx.Client(
            base_url=cfg.rerank.base_url, timeout=httpx.Timeout(60.0, connect=5.0)
        )

    def rerank(self, query: str, docs: list[str], top_n: int) -> list[RerankResult]:
        if not docs:
            return []
        resp = self._client.post(
            "/v1/rerank",
            json={"model": self._model, "query": query, "documents": docs, "top_n": len(docs)},
        )
        resp.raise_for_status()
        results = resp.json()["results"]
        scores = _probabilities([float(r["relevance_score"]) for r in results])
        ranked = sorted(
            (RerankResult(index=int(r["index"]), score=s) for r, s in zip(results, scores, strict=True)),
            key=lambda r: r.score,
            reverse=True,
        )
        return ranked[:top_n]
