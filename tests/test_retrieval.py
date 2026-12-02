"""Tests for relevance-filtered ("up to n") retrieval and prompt grounding."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

from src.core.config import Settings
from src.core.rag_chain import RAGChain
from src.core.retrievers import RelevanceRetriever


def make_doc(title: str, content: str, id: str) -> Document:
    return Document(
        id=id,
        page_content=content,
        metadata={"source_id": "s1", "source_title": title, "source_type": "pdf"},
    )


class FakeKnowledgeBase:
    """In-memory stand-in: ``dense`` maps doc id to a fixed cosine score.

    Applies the score thresholds and limit the way Qdrant does.
    """

    def __init__(self, dense: dict[str, float], docs: list[Document]) -> None:
        self.dense = dense
        self.docs = docs
        self.get_all_calls = 0
        self.include_ids: list[str] = []
        self.min_score: float | None = None
        self.include_min_score: float | None = None

    def get_all_documents(self) -> list[Document]:
        self.get_all_calls += 1
        return list(self.docs)

    def count_documents(self) -> int:
        return len(self.docs)

    def dense_search(
        self, query: str, *, min_score, limit, include_ids=(), include_min_score=-1.0
    ):
        self.include_ids = list(include_ids)
        self.min_score, self.include_min_score = min_score, include_min_score
        by_id = {doc.id: doc for doc in self.docs if doc.id in self.dense}
        ranked = sorted(by_id, key=lambda i: self.dense[i], reverse=True)
        top = [i for i in ranked if self.dense[i] >= min_score][:limit]
        extra = [i for i in include_ids if i in by_id and self.dense[i] >= include_min_score]
        wanted = list(dict.fromkeys([*top, *extra]))
        return [(by_id[i], self.dense[i]) for i in wanted]


def fillers(count: int = 8) -> list[Document]:
    return [make_doc(f"Filler {i}", f"filler prose number {i}", f"f{i}") for i in range(count)]


def build(dense: dict[str, float], docs: list[Document], **overrides):
    kb = FakeKnowledgeBase(dense, docs)
    return RelevanceRetriever(kb, Settings(**overrides)), kb


def titles(documents: list[Document]) -> list[str]:
    return [d.metadata["source_title"] for d in documents]


class TestRelevanceRetriever:
    def test_drops_dense_hit_below_the_floor_and_keeps_one_above(self):
        strong, weak = make_doc("Strong", "alpha", "a"), make_doc("Weak", "beta", "b")
        retriever, _ = build({"a": 0.9, "b": 0.5}, [strong, weak])

        assert titles(retriever.retrieve("zzz")) == ["Strong"]

    def test_returns_nothing_when_nothing_is_relevant(self):
        docs = [make_doc("Weak", "alpha", "a"), make_doc("Weaker", "beta", "b")]
        retriever, _ = build({"a": 0.10, "b": 0.05}, docs)

        assert retriever.retrieve("zzz") == []

    def test_returns_every_relevant_document_without_a_cap(self):
        docs = [make_doc(f"Doc {i}", f"content {i}", f"d{i}") for i in range(30)]
        retriever, _ = build({d.id: 0.9 for d in docs}, docs)

        assert len(retriever.retrieve("zzz")) == 30

    def test_results_are_ordered_by_relevance(self):
        docs = [make_doc(f"Doc {i}", f"content {i}", f"d{i}") for i in range(3)]
        retriever, _ = build({"d0": 0.6, "d1": 0.9, "d2": 0.75}, docs)

        assert [d.id for d in retriever.retrieve("zzz")] == ["d1", "d2", "d0"]

    def test_document_found_by_both_sides_appears_once_with_fused_relevance(self):
        shared = make_doc("Shared", "predictive policing", "a")
        retriever, _ = build({"a": 0.8}, [shared, *fillers()])

        (hit,) = retriever.retrieve_scored("predictive policing")

        assert hit.document is shared
        assert 0 < hit.keyword <= 1
        assert hit.relevance == pytest.approx(0.7 * 0.8 + 0.3 * hit.keyword)

    def test_keyword_boost_lifts_a_borderline_dense_doc_over_the_floor(self):
        doc = make_doc("Borderline", "predictive policing predictive policing", "a")
        retriever, _ = build({"a": 0.5}, [doc, *fillers()])  # 0.7 * 0.5 = 0.35 < 0.40

        assert retriever.retrieve("unrelated words") == []
        assert retriever.retrieve("predictive policing") == [doc]

    def test_query_terms_absent_from_the_corpus_give_zero_keyword_score(self):
        doc = make_doc("Weak", "predictive policing", "a")
        retriever, _ = build({"a": 0.5}, [doc, *fillers()])

        assert retriever.retrieve("xyzzy plugh") == []
        assert retriever.retrieve_scored("xyzzy plugh") == []

    def test_keyword_coverage_is_absolute_and_capped_at_one(self):
        doc = make_doc("Doc", "predictive policing " * 5, "a")
        retriever, _ = build({"a": 0.9}, [doc, *fillers()])

        exact = retriever.retrieve_scored("predictive policing")[0].keyword
        diluted = retriever.retrieve_scored("predictive policing unknownx unknowny")[0].keyword

        assert diluted < exact <= 1.0

    def test_keyword_candidates_are_fetched_by_id_and_scored_with_real_cosine(self):
        top = make_doc("Top", "alpha", "a")
        keyword_hit = make_doc("Keyword", "predictive policing", "b")
        retriever, kb = build(
            {"a": 0.9, "b": 0.45},
            [top, keyword_hit, *fillers()],
            retrieval_min_relevance=0.0,
        )

        hits = {h.document.id: h for h in retriever.retrieve_scored("predictive policing")}

        assert kb.include_ids == ["b"]
        assert hits["b"].dense == pytest.approx(0.45)
        assert hits["b"].keyword > 0

    def test_every_keyword_match_is_a_candidate_not_only_a_top_k(self):
        matches = [make_doc(f"M{i}", f"policing note {i}", f"m{i}") for i in range(40)]
        retriever, kb = build({}, [*matches, *fillers()])

        retriever.retrieve("policing")

        assert sorted(kb.include_ids) == sorted(d.id for d in matches)

    def test_cosine_cutoffs_sent_to_the_store_follow_the_fusion_formula(self):
        doc = make_doc("Doc", "predictive policing", "a")
        retriever, kb = build({"a": 0.9}, [doc, *fillers()])

        (hit,) = retriever.retrieve_scored("predictive policing")

        # No keyword match: 0.7 * cos >= 0.40.
        assert kb.min_score == pytest.approx(0.40 / 0.7, abs=1e-5)
        # Best keyword match lowers the cosine it needs.
        assert kb.include_min_score == pytest.approx(
            (0.40 - 0.3 * hit.keyword) / 0.7, abs=1e-5
        )

    def test_a_document_exactly_at_the_floor_is_kept(self):
        doc = make_doc("Edge", "alpha", "a")
        retriever, _ = build({"a": 0.4 / 0.7}, [doc])

        assert retriever.retrieve("zzz") == [doc]

    @pytest.mark.parametrize("weight", [0, -0.5])
    def test_dense_weight_must_be_positive(self, weight):
        with pytest.raises(ValidationError):
            Settings(vec_weight=weight)

    def test_document_missing_from_the_dense_store_is_never_returned(self):
        ghost = make_doc("Ghost", "predictive policing", "ghost")
        retriever, _ = build({}, [ghost, *fillers()], retrieval_min_relevance=0.0)

        assert retriever.retrieve("predictive policing") == []

    def test_index_is_reused_while_the_count_is_unchanged_then_rebuilt(self):
        first = make_doc("First", "alpha beta", "a")
        retriever, kb = build({"a": 0.9}, [first, *fillers()])

        retriever.retrieve("alpha")
        retriever.retrieve("beta")
        assert kb.get_all_calls == 1

        new = make_doc("New", "gamma delta", "n")
        kb.docs.append(new)
        kb.dense["n"] = 0.5
        hit = {h.document.id: h for h in retriever.retrieve_scored("gamma")}["n"]

        assert kb.get_all_calls == 2
        assert hit.keyword > 0

    def test_matching_ignores_case_and_punctuation(self):
        doc = make_doc("Doc", "Policing algorithms", "a")
        retriever, _ = build({"a": 0.9}, [doc, *fillers()])

        assert retriever.retrieve_scored("Policing?")[0].keyword > 0

    def test_weights_are_normalised(self):
        doc = make_doc("Doc", "predictive policing", "a")
        docs = [doc, *fillers()]
        scaled, _ = build({"a": 0.8}, docs, vec_weight=7, bm25_weight=3)
        unit, _ = build({"a": 0.8}, docs, vec_weight=0.7, bm25_weight=0.3)

        assert scaled.retrieve_scored("predictive policing")[0].relevance == pytest.approx(
            unit.retrieve_scored("predictive policing")[0].relevance
        )


class TestPromptGrounding:
    """Nothing relevant must not be announced to the user."""

    @staticmethod
    def _chain() -> tuple[RAGChain, dict]:
        chain = object.__new__(RAGChain)  # bypass the heavy __init__
        captured: dict = {}

        def fake_model(prompt_value):
            captured["prompt"] = prompt_value.to_string()
            return AIMessage(content="an answer")

        chain._llm = RunnableLambda(fake_model)
        return chain, captured

    def test_without_documents_it_declines_without_sources(self):
        chain, captured = self._chain()

        result = chain.answer("What is RAG?", "profile text", "", [])

        assert result.sources == []
        assert result.answer == "an answer"
        assert "based ONLY on the following context" not in captured["prompt"]
        assert "do NOT fabricate" not in captured["prompt"]
        assert "What is RAG?" in captured["prompt"]

    def test_with_documents_it_grounds_the_answer(self):
        chain, captured = self._chain()
        documents = [make_doc("A paper", "Predictive policing is ...", "a")]

        result = chain.answer("What is predictive policing?", "profile text", "", documents)

        assert "based ONLY on the following context" in captured["prompt"]
        assert "Predictive policing is ..." in captured["prompt"]
        assert len(result.sources) == 1
        assert result.sources[0]["source_title"] == "A paper"

    def test_invoke_retrieves_exactly_once(self):
        chain, _ = self._chain()

        class CountingRetriever:
            def __init__(self) -> None:
                self.calls = 0

            def retrieve(self, query: str) -> list[Document]:
                self.calls += 1
                return []

        chain._retriever = CountingRetriever()

        chain.invoke("question", "profile")

        assert chain._retriever.calls == 1
