"""The live knowledge base in Qdrant. Read only: nothing here writes a point."""

import pytest

from responsible_rag.adapters.vectors.qdrant import QdrantVectorStore
from responsible_rag.config import Settings


@pytest.fixture()
def store(qdrant_url):
    host, port = qdrant_url.removeprefix("http://").split(":")
    return QdrantVectorStore(Settings(_env_file=None, vectors={"qdrant_host": host, "qdrant_port": int(port)}))


def test_kb_collection_exists_and_has_points(qdrant_url):
    import httpx

    info = httpx.get(f"{qdrant_url}/collections/rag_kb_collection", timeout=5).json()["result"]
    assert info["points_count"] > 0
    assert info["config"]["params"]["vectors"]["size"] == 1024


def test_search_returns_chunks_with_citation_metadata(store):
    hits = store.search("kb", [0.05] * 1024, 5)

    assert len(hits) == 5
    for hit in hits:
        assert hit.text.strip()
        assert hit.metadata["source_id"] and hit.metadata["title"]
