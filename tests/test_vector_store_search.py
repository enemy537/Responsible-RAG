"""Tests for KnowledgeBase.dense_search, count_documents and get_all_documents."""

import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from qdrant_client.models import HasIdCondition

from src.core.vector_store import KnowledgeBase


def pt(id_, score, content, **meta):
    return SimpleNamespace(
        id=id_, score=score, payload={"page_content": content, "metadata": meta},
    )


class FakeClient:
    def __init__(self, responses=(), scroll_points=(), count=0):
        self.responses = [SimpleNamespace(points=p) for p in responses]
        self.scroll_points = list(scroll_points)
        self.total = count
        self.calls = []

    def query_batch_points(self, collection_name, requests):
        self.calls.append((collection_name, requests))
        return self.responses

    def scroll(self, **kwargs):
        return self.scroll_points, None

    def count(self, collection_name, exact=False):
        return SimpleNamespace(count=self.total)


class StubEmbedding:
    def embed_query(self, query):
        return [0.1, 0.2]


def make_kb(client):
    kb = object.__new__(KnowledgeBase)
    kb._client = client
    kb._embedding_function = StubEmbedding()
    kb._collection_name = "c"
    return kb


def test_request_count_and_include_ids_filter():
    client = FakeClient(responses=[[pt(1, 0.5, "a")]])
    kb = make_kb(client)
    kb.dense_search("q", min_score=0.5, limit=5)
    assert len(client.calls[0][1]) == 1

    client = FakeClient(responses=[[pt(1, 0.5, "a")], []])
    make_kb(client).dense_search(
        "q", min_score=0.5, limit=5, include_ids=["x", "y"], include_min_score=0.2
    )
    name, reqs = client.calls[0]
    assert name == "c" and len(reqs) == 2
    cond = reqs[1].filter.must[0]
    assert isinstance(cond, HasIdCondition) and cond.has_id == ["x", "y"]
    assert reqs[1].limit == 2 and reqs[0].limit == 5


def test_score_thresholds_are_sent_to_qdrant():
    client = FakeClient(responses=[[], []])
    make_kb(client).dense_search(
        "q", min_score=0.57, limit=9, include_ids=["x"], include_min_score=0.14
    )
    dense, by_id = client.calls[0][1]
    assert dense.score_threshold == 0.57
    assert by_id.score_threshold == 0.14


def test_duplicate_point_appears_once():
    client = FakeClient(responses=[[pt(1, 0.5, "a")], [pt(1, 0.5, "a"), pt(2, 0.2, "b")]])
    hits = make_kb(client).dense_search("q", min_score=0, limit=5, include_ids=["1", "2"])
    assert [d.id for d, _ in hits] == ["1", "2"]


def test_sorted_by_score_with_string_ids():
    client = FakeClient(responses=[[pt(1, 0.2, "a"), pt(2, 0.9, "b", source_id="s")]])
    hits = make_kb(client).dense_search("q", min_score=0, limit=5)
    assert [(d.id, s) for d, s in hits] == [("2", 0.9), ("1", 0.2)]
    assert hits[0][0].metadata == {"source_id": "s"}


def test_blank_points_dropped():
    client = FakeClient(responses=[[pt(1, 0.9, ""), pt(2, 0.8, "  \n"), pt(3, 0.1, "ok")]])
    hits = make_kb(client).dense_search("q", min_score=0, limit=5)
    assert [d.id for d, _ in hits] == ["3"]


def test_count_documents():
    assert make_kb(FakeClient(count=7)).count_documents() == 7


def test_get_all_documents_sets_ids_and_skips_blanks():
    client = FakeClient(scroll_points=[pt(1, 0, "a", k="v"), pt(2, 0, ""), pt(3, 0, "b")])
    docs = make_kb(client).get_all_documents()
    assert [(d.id, d.page_content) for d in docs] == [("1", "a"), ("3", "b")]
    assert docs[0].metadata == {"k": "v"}
