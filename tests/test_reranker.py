"""Tests for second-stage cross-encoder re-ranking."""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from langchain_core.documents import Document

from src.core import reranker as reranker_module
from src.core.config import Settings
from src.core.rag_chain import RAGChain
from src.core.reranker import (
    RERANKER_MODEL,
    FastEmbedCrossEncoder,
    ThresholdReranker,
    create_reranker,
)


def doc(id_: str, text: str | None = None) -> Document:
    return Document(id=id_, page_content=text or f"text {id_}", metadata={"source_id": id_})


class FixedCrossEncoder:
    """Scores each text from a table; records the calls it received."""

    def __init__(self, scores: dict[str, float]) -> None:
        self.scores = scores
        self.calls: list[tuple[str, list[str]]] = []

    def score(self, query: str, texts: list[str]) -> list[float]:
        self.calls.append((query, texts))
        return [self.scores[t] for t in texts]


def reranker(scores: dict[str, float], min_score: float = 0.01):
    encoder = FixedCrossEncoder(scores)
    return ThresholdReranker(cross_encoder=encoder, min_score=min_score), encoder


class TestThresholdReranker:
    def test_keeps_documents_at_or_above_the_threshold_best_first(self):
        docs = [doc("a"), doc("b"), doc("c"), doc("d")]
        rr, _ = reranker({"text a": 0.02, "text b": 0.70, "text c": 0.003, "text d": 0.01})

        kept = rr.compress_documents(docs, "q")

        assert [d.id for d in kept] == ["b", "a", "d"]

    def test_returns_nothing_when_no_document_clears_the_threshold(self):
        rr, _ = reranker({"text a": 0.004, "text b": 0.0})

        assert rr.compress_documents([doc("a"), doc("b")], "q") == []

    def test_has_no_cap_on_the_number_kept(self):
        docs = [doc(str(i)) for i in range(100)]
        rr, _ = reranker({d.page_content: 0.9 for d in docs})

        assert len(rr.compress_documents(docs, "q")) == 100

    def test_no_documents_means_no_model_call(self):
        rr, encoder = reranker({})

        assert rr.compress_documents([], "q") == []
        assert encoder.calls == []

    def test_scores_the_query_against_each_chunk_text(self):
        rr, encoder = reranker({"alpha": 0.5, "beta": 0.5})

        rr.compress_documents([doc("a", "alpha"), doc("b", "beta")], "what is alpha?")

        assert encoder.calls == [("what is alpha?", ["alpha", "beta"])]

    def test_does_not_mutate_the_input_documents(self):
        original = doc("a")
        rr, _ = reranker({"text a": 0.5})

        rr.compress_documents([original], "q")

        assert original.metadata == {"source_id": "a"}


class FakeTextCrossEncoder:
    """Stands in for fastembed's model: returns fixed logits."""

    def __init__(self, logits: list[float]) -> None:
        self.logits = logits
        self.calls: list[tuple[str, list[str]]] = []

    def rerank(self, query: str, documents: list[str], batch_size: int = 64):
        self.calls.append((query, list(documents)))
        self.batch_size = batch_size
        return iter(self.logits)


class TestFastEmbedCrossEncoder:
    def test_turns_model_logits_into_probabilities_in_input_order(self):
        encoder = object.__new__(FastEmbedCrossEncoder)  # skip loading the model
        encoder._model = FakeTextCrossEncoder([2.0, -3.0, 0.0])

        scores = encoder.score("q", ["a", "b", "c"])

        assert scores == pytest.approx(
            [1 / (1 + math.exp(-2)), 1 / (1 + math.exp(3)), 0.5]
        )
        assert encoder._model.calls == [("q", ["a", "b", "c"])]

    def test_scores_in_small_batches_to_bound_memory(self):
        encoder = object.__new__(FastEmbedCrossEncoder)
        encoder._model = FakeTextCrossEncoder([0.0])

        encoder.score("q", ["a"])

        # fastembed's default of 64 exceeded the 2 GB production memory limit.
        assert encoder._model.batch_size == 8


class TestCreateReranker:
    @pytest.fixture
    def loaded(self, monkeypatch):
        """Replace the model loader; record the cache dir it was given."""
        seen: dict = {}

        class StubEncoder:
            def __init__(self, cache_dir=None):
                seen["cache_dir"] = cache_dir

            def score(self, query, texts):
                return [0.0 for _ in texts]

        monkeypatch.setattr(reranker_module, "FastEmbedCrossEncoder", StubEncoder)
        return seen

    def test_on_by_default_with_the_configured_threshold(self, loaded):
        rr = create_reranker(Settings(_env_file=None, reranker_min_score=0.2))

        assert rr is not None
        assert rr.min_score == 0.2
        assert loaded == {"cache_dir": None}

    def test_uses_the_configured_cache_dir(self, loaded):
        create_reranker(Settings(_env_file=None, reranker_cache_dir="/opt/models"))

        assert loaded == {"cache_dir": "/opt/models"}

    def test_can_be_turned_off(self, loaded):
        assert create_reranker(Settings(_env_file=None, reranker_enabled=False)) is None
        assert loaded == {}

    @pytest.mark.parametrize("value", [-0.1, 1.1])
    def test_threshold_must_be_a_probability(self, value):
        with pytest.raises(ValueError):
            Settings(_env_file=None, reranker_min_score=value)

    def test_the_docker_image_bakes_in_the_same_model(self):
        dockerfile = os.path.join(os.path.dirname(__file__), "..", "backend", "Dockerfile")
        with open(dockerfile, encoding="utf-8") as f:
            assert f"ARG RERANKER_MODEL={RERANKER_MODEL}" in f.read()


class TestChainReranking:
    @staticmethod
    def _chain(first_stage: list[Document], reranker) -> RAGChain:
        chain = object.__new__(RAGChain)  # bypass the heavy __init__

        class StubRetriever:
            def retrieve(self, query: str) -> list[Document]:
                return list(first_stage)

        chain._retriever = StubRetriever()
        chain._reranker = reranker
        return chain

    def test_keeps_only_what_the_reranker_confirms(self):
        rr, encoder = reranker({"text a": 0.001, "text b": 0.4})
        chain = self._chain([doc("a"), doc("b")], rr)

        assert [d.id for d in chain._retrieve("rewritten query")] == ["b"]
        assert encoder.calls[0][0] == "rewritten query"

    def test_reranker_failure_falls_back_to_first_stage_documents(self, caplog):
        class BrokenEncoder:
            def score(self, query, texts):
                raise RuntimeError("reranker down")

        rr = ThresholdReranker(cross_encoder=BrokenEncoder(), min_score=0.01)
        first_stage = [doc("a"), doc("b")]
        chain = self._chain(first_stage, rr)

        assert chain._retrieve("q") == first_stage
        assert "Re-ranking failed" in caplog.text

    def test_reranker_not_called_when_first_stage_finds_nothing(self):
        rr, encoder = reranker({})
        chain = self._chain([], rr)

        assert chain._retrieve("q") == []
        assert encoder.calls == []

    def test_without_a_reranker_first_stage_results_pass_through(self):
        first_stage = [doc("a")]
        chain = self._chain(first_stage, None)

        assert chain._retrieve("q") == first_stage
