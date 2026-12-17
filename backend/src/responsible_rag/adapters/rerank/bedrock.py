"""AWS reranker: Bedrock ``rerank`` (amazon.rerank-v1:0), called in ``cfg.rerank.region``.

Amazon Rerank is not offered in the app region (us-east-2), so this client is
deliberately created in another region (spec §4.3).
"""

from __future__ import annotations

from typing import Any

import boto3

from responsible_rag.adapters.ports import RerankResult
from responsible_rag.config import Settings

_MAX_SOURCES = 1000


class BedrockReranker:
    def __init__(self, cfg: Settings, client: Any = None) -> None:
        region = cfg.rerank.region
        self._model_arn = f"arn:aws:bedrock:{region}::foundation-model/{cfg.rerank.model}"
        self._client = client or boto3.client("bedrock-agent-runtime", region_name=region)

    def rerank(self, query: str, docs: list[str], top_n: int) -> list[RerankResult]:
        if not docs:
            return []
        docs = docs[:_MAX_SOURCES]
        resp = self._client.rerank(
            queries=[{"type": "TEXT", "textQuery": {"text": query}}],
            sources=[
                {
                    "type": "INLINE",
                    "inlineDocumentSource": {"type": "TEXT", "textDocument": {"text": d}},
                }
                for d in docs
            ],
            rerankingConfiguration={
                "type": "BEDROCK_RERANKING_MODEL",
                "bedrockRerankingConfiguration": {
                    "modelConfiguration": {"modelArn": self._model_arn},
                    "numberOfResults": min(top_n, len(docs)),
                },
            },
        )
        results = [RerankResult(index=r["index"], score=r["relevanceScore"]) for r in resp["results"]]
        return sorted(results, key=lambda r: r.score, reverse=True)[:top_n]
