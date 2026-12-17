"""Local vector store: Qdrant, using the existing LangChain payload layout.

Each point is ``{page_content, metadata{...}}`` with a single unnamed dense
cosine vector (``rag_kb_collection`` / ``rag_profiles_collection``).
"""

from __future__ import annotations

import uuid
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    HnswConfigDiff,
    MatchValue,
    PointStruct,
    VectorParams,
)

from responsible_rag.adapters.ports import VectorHit, VectorRecord
from responsible_rag.config import Settings

_UPSERT_BATCH = 128


def _point_id(record_id: str) -> str:
    """Qdrant ids are UUIDs or ints; derive a stable UUID from any other string."""
    try:
        return str(uuid.UUID(record_id))
    except ValueError:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, record_id))


def _filter(conditions: dict[str, Any]) -> Filter:
    return Filter(
        must=[FieldCondition(key=f"metadata.{k}", match=MatchValue(value=v)) for k, v in conditions.items()]
    )


class QdrantVectorStore:
    def __init__(self, cfg: Settings, client: QdrantClient | None = None) -> None:
        self._cfg = cfg
        v = cfg.vectors
        self._collections = {"kb": v.kb_collection, "profiles": v.profiles_collection}
        self._client = client or QdrantClient(url=f"http://{v.qdrant_host}:{v.qdrant_port}", timeout=120)
        self._ready: set[str] = set()

    def _collection(self, index: str) -> str:
        try:
            return self._collections[index]
        except KeyError:
            raise ValueError(f"Unknown vector index {index!r}; expected 'kb' or 'profiles'") from None

    def _ensure(self, name: str) -> None:
        if name in self._ready:
            return
        if not self._client.collection_exists(name):
            self._client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(
                    size=self._cfg.embeddings.dimension,
                    distance=Distance.COSINE,
                    hnsw_config=HnswConfigDiff(m=16, ef_construct=100),
                ),
            )
        self._ready.add(name)

    def search(
        self, index: str, vector: list[float], k: int, filter: dict[str, Any] | None = None
    ) -> list[VectorHit]:
        name = self._collection(index)
        if not self._client.collection_exists(name):
            return []
        response = self._client.query_points(
            collection_name=name,
            query=vector,
            limit=k,
            query_filter=_filter(filter) if filter else None,
            with_payload=True,
        )
        hits = []
        for point in response.points:
            payload = point.payload or {}
            hits.append(
                VectorHit(
                    id=str(point.id),
                    score=float(point.score),
                    text=payload.get("page_content", ""),
                    metadata=dict(payload.get("metadata") or {}),
                )
            )
        return hits

    def upsert(self, index: str, records: list[VectorRecord]) -> None:
        name = self._collection(index)
        self._ensure(name)
        for i in range(0, len(records), _UPSERT_BATCH):
            self._client.upsert(
                collection_name=name,
                points=[
                    PointStruct(
                        id=_point_id(r.id),
                        vector=r.vector,
                        payload={"page_content": r.text, "metadata": r.metadata},
                    )
                    for r in records[i : i + _UPSERT_BATCH]
                ],
            )

    def delete_by_source(self, index: str, source_id: str) -> None:
        name = self._collection(index)
        if not self._client.collection_exists(name):
            return
        self._client.delete(
            collection_name=name,
            points_selector=FilterSelector(filter=_filter({"source_id": source_id})),
        )
