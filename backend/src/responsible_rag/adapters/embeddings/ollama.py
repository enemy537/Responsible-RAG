"""Local embedder: Ollama ``/api/embed`` (``bge-large``, 1024 dims, normalized)."""

from __future__ import annotations

import httpx

from responsible_rag.adapters.embeddings import clean_text, validate_embeddings
from responsible_rag.config import Settings

_BATCH = 32


class OllamaEmbedder:
    def __init__(self, cfg: Settings, client: httpx.Client | None = None) -> None:
        self._cfg = cfg.embeddings
        self._client = client or httpx.Client(
            base_url=self._cfg.base_url,
            timeout=httpx.Timeout(120.0, connect=5.0),
            transport=httpx.HTTPTransport(retries=2),
        )

    @property
    def dimension(self) -> int:
        return self._cfg.dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), _BATCH):
            batch = [clean_text(t) for t in texts[i : i + _BATCH]]
            resp = self._client.post("/api/embed", json={"model": self._cfg.model, "input": batch})
            resp.raise_for_status()
            vectors = resp.json()["embeddings"]
            if len(vectors) != len(batch):
                raise RuntimeError(f"Ollama returned {len(vectors)} vectors for {len(batch)} texts")
            validate_embeddings(vectors, expected_dim=self._cfg.dimension)
            out.extend(vectors)
        return out

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]
