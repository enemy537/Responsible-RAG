"""AWS vector store: S3 Vectors (indexes ``kb`` and ``profiles``).

The chunk text is stored as the ``chunk_text`` metadata key next to the source
and citation fields. The indexes must be created with ``chunk_text`` (and any
long citation field) in ``nonFilterableMetadataKeys``, which keeps the 2 KB
filterable-metadata limit for ``source_id`` and the short filter fields.
"""

from __future__ import annotations

from typing import Any

import boto3

from responsible_rag.adapters.ports import VectorHit, VectorRecord
from responsible_rag.config import Settings

_TEXT_KEY = "chunk_text"
_PUT_BATCH = 500  # S3 Vectors limit per put/delete call


def _clean(metadata: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in metadata.items() if v is not None}


class S3VectorStore:
    def __init__(self, cfg: Settings, client: Any = None) -> None:
        v = cfg.vectors
        self._bucket = v.s3vectors_bucket
        self._indexes = {"kb": v.s3vectors_kb_index, "profiles": v.s3vectors_profiles_index}
        self._client = client or boto3.client("s3vectors", region_name=v.aws_region)

    def _index(self, index: str) -> str:
        try:
            return self._indexes[index]
        except KeyError:
            raise ValueError(f"Unknown vector index {index!r}; expected 'kb' or 'profiles'") from None

    def search(
        self, index: str, vector: list[float], k: int, filter: dict[str, Any] | None = None
    ) -> list[VectorHit]:
        args: dict[str, Any] = {
            "vectorBucketName": self._bucket,
            "indexName": self._index(index),
            "topK": k,
            "queryVector": {"float32": vector},
            "returnMetadata": True,
            "returnDistance": True,
        }
        if filter:
            args["filter"] = (
                {"$and": [{key: {"$eq": val}} for key, val in filter.items()]}
                if len(filter) > 1
                else {key: {"$eq": val} for key, val in filter.items()}
            )
        hits = []
        for item in self._client.query_vectors(**args)["vectors"]:
            metadata = dict(item.get("metadata") or {})
            text = metadata.pop(_TEXT_KEY, "")
            # Cosine index: distance = 1 - similarity.
            hits.append(
                VectorHit(
                    id=item["key"],
                    score=1.0 - float(item["distance"]),
                    text=text,
                    metadata=metadata,
                )
            )
        return hits

    def upsert(self, index: str, records: list[VectorRecord]) -> None:
        name = self._index(index)
        for i in range(0, len(records), _PUT_BATCH):
            self._client.put_vectors(
                vectorBucketName=self._bucket,
                indexName=name,
                vectors=[
                    {
                        "key": r.id,
                        "data": {"float32": r.vector},
                        "metadata": {**_clean(r.metadata), _TEXT_KEY: r.text},
                    }
                    for r in records[i : i + _PUT_BATCH]
                ],
            )

    def delete_by_source(self, index: str, source_id: str) -> None:
        name = self._index(index)
        keys: list[str] = []
        token: str | None = None
        while True:
            args: dict[str, Any] = {
                "vectorBucketName": self._bucket,
                "indexName": name,
                "returnMetadata": True,
            }
            if token:
                args["nextToken"] = token
            page = self._client.list_vectors(**args)
            keys += [
                v["key"]
                for v in page.get("vectors", [])
                if (v.get("metadata") or {}).get("source_id") == source_id
            ]
            token = page.get("nextToken")
            if not token:
                break
        for i in range(0, len(keys), _PUT_BATCH):
            self._client.delete_vectors(
                vectorBucketName=self._bucket, indexName=name, keys=keys[i : i + _PUT_BATCH]
            )
