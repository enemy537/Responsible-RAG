"""AWS embedder: Bedrock Titan Text Embeddings v2 (normalized, 1024 dims)."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import boto3

from responsible_rag.adapters.embeddings import clean_text, validate_embeddings
from responsible_rag.config import Settings

_WORKERS = 8  # Titan embeds one text per call


class TitanEmbedder:
    def __init__(self, cfg: Settings, client: Any = None) -> None:
        self._cfg = cfg.embeddings
        self._client = client or boto3.client("bedrock-runtime", region_name=self._cfg.aws_region)

    @property
    def dimension(self) -> int:
        return self._cfg.dimension

    def _embed_one(self, text: str) -> list[float]:
        body = json.dumps(
            {"inputText": clean_text(text), "dimensions": self._cfg.dimension, "normalize": True}
        )
        resp = self._client.invoke_model(
            modelId=self._cfg.model,
            body=body,
            contentType="application/json",
            accept="application/json",
        )
        return json.loads(resp["body"].read())["embedding"]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if len(texts) <= 1:
            vectors = [self._embed_one(t) for t in texts]
        else:
            with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
                vectors = list(pool.map(self._embed_one, texts))
        if vectors:
            validate_embeddings(vectors, expected_dim=self._cfg.dimension)
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]
