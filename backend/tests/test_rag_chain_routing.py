"""RAGChain routing: intent decides retrieval and which prompt reaches the LLM."""

import json

import pytest
from langchain_core.documents import Document

from responsible_rag.adapters.llm import LLMTruncated
from responsible_rag.config import Settings
from responsible_rag.rag.chain import RAGChain, RAGResult
from responsible_rag.rag.guardrails import SAFE_FALLBACK
from responsible_rag.rag.retrieval import ScoredDocument
from responsible_rag.rag.router import KnowledgeSummary, KnowledgeSummaryProvider

GROUNDED_MARK = "ONLY on the following context"
META_MARK = "The user asks about you"
SMALLTALK_MARK = "The user says"


class FakeRetriever:
    def __init__(self, docs: list[Document] | None = None) -> None:
        self.docs = docs or []
        self.queries: list[str] = []

    def retrieve_with_stats(self, query: str):
        self.queries.append(query)
        return [ScoredDocument(doc, 0.9, 0.8, True) for doc in self.docs], 0


class FakeModel:
    """Answers the router with a fixed route and records answer prompts."""

    def __init__(self, label: str = "question", search_query: str = "", answer: str = "fake answer") -> None:
        self.label = label
        self.search_query = search_query
        self.answer = answer
        self.classifier_prompts: list[str] = []
        self.answer_prompts: list[str] = []

    def complete(self, messages, *, role="answer", **_):
        text = "\n".join(m["content"] for m in messages)
        if role == "router":
            self.classifier_prompts.append(text)
            return json.dumps({"intent": self.label, "search_query": self.search_query})
        self.answer_prompts.append(text)
        return self.answer


def make_doc(title="Paper A", content="Predictive policing is ...", sid="s1"):
    return Document(
        page_content=content,
        metadata={"source_id": sid, "source_title": title, "source_type": "pdf"},
    )


def build_chain(docs=None, label="question", summary=None, search_query=""):
    chain = object.__new__(RAGChain)  # bypass the heavy __init__ (no network)
    model = FakeModel(label, search_query)
    retriever = FakeRetriever(docs)
    chain._llm = model
    chain._settings = Settings(_env_file=None)
    chain._retriever = retriever
    chain._summary_provider = KnowledgeSummaryProvider(
        lambda: summary or KnowledgeSummary(total_sources=2, tags=["privacy", "bias"], titles=["Paper A"])
    )
    return chain, retriever, model


@pytest.mark.parametrize(
    ("message", "intent", "marker"),
    [
        ("what can you do?", "meta", META_MARK),
        ("que peux-tu faire ?", "meta", META_MARK),
        ("hi", "smalltalk", SMALLTALK_MARK),
        ("merci", "smalltalk", SMALLTALK_MARK),
    ],
)
def test_meta_and_smalltalk_skip_retrieval(message, intent, marker):
    chain, retriever, model = build_chain(docs=[make_doc()], label=intent)

    result = chain.invoke(message, "profile", "")

    assert retriever.queries == []
    assert result.sources == []
    assert result.intent == intent
    assert result.answer == "fake answer"
    assert len(model.classifier_prompts) == 1  # one routing call per turn
    assert len(model.answer_prompts) == 1
    assert marker in model.answer_prompts[0]
    assert "Predictive policing is" not in model.answer_prompts[0]


def test_question_with_docs_is_grounded_and_cites_sources():
    chain, retriever, model = build_chain(docs=[make_doc(), make_doc("Paper B", "More text", "s2")])
    message = "What does the literature say about predictive policing and community trust?"

    result = chain.invoke(message, "profile text", "memo")

    assert retriever.queries == [message]
    assert result.intent == "question"
    assert [s["source_title"] for s in result.sources] == ["Paper A", "Paper B"]
    prompt = model.answer_prompts[0]
    assert GROUNDED_MARK in prompt
    assert "[1]: Paper A" in prompt and "[2]: Paper B" in prompt
    assert "profile text" in prompt and "memo" in prompt


def test_question_without_docs_declines_without_calling_the_answer_model():
    chain, retriever, model = build_chain(docs=[])
    message = "What is the history of predictive policing programs in Canada?"

    result = chain.invoke(message, "profile")

    assert len(retriever.queries) == 1
    assert result.sources == []
    assert result.intent == "question"
    assert model.answer_prompts == []  # deterministic decline: no LLM call
    assert "will not answer from general knowledge" in result.answer
    assert "privacy, bias" in result.answer  # topics offered come from the knowledge summary


def test_router_sees_the_conversation_memory():
    chain, retriever, model = build_chain(docs=[], label="meta")

    result = chain.invoke("capabilities overview", "profile", "Summary:\nwe discussed AIDA")

    assert len(model.classifier_prompts) == 1
    assert "we discussed AIDA" in model.classifier_prompts[0]
    assert result.intent == "meta"
    assert retriever.queries == []


def test_follow_up_is_searched_with_the_rewritten_query():
    rewritten = "facial recognition regulation in Canada"
    chain, retriever, model = build_chain(docs=[make_doc()], search_query=rewritten)

    result = chain.invoke("and in Canada?", "profile", "user: what is facial recognition?")

    assert retriever.queries == [rewritten]
    assert result.search_query == rewritten
    # The answer still responds to what the user actually wrote.
    assert "Question: and in Canada?" in model.answer_prompts[0]


def test_llm_router_question_retrieves_exactly_once():
    chain, retriever, model = build_chain(docs=[make_doc()], label="question")

    result = chain.invoke("PIPEDA basics", "profile")

    assert len(model.classifier_prompts) == 1
    assert retriever.queries == ["PIPEDA basics"]
    assert result.intent == "question"
    assert GROUNDED_MARK in model.answer_prompts[0]


def test_greeting_plus_question_is_retrieved():
    chain, retriever, _ = build_chain(docs=[make_doc()])
    result = chain.invoke("hi, what is predictive policing and why does it matter?", "profile")
    assert len(retriever.queries) == 1
    assert result.intent == "question"


def test_router_failure_falls_back_to_question_and_retrieves():
    chain, retriever, _ = build_chain(docs=[])

    class RouterDown(FakeModel):
        def complete(self, messages, *, role="answer", **kw):
            if role == "router":
                raise RuntimeError("llm down for routing")
            return super().complete(messages, role=role, **kw)

    chain._llm = RouterDown()

    result = chain.invoke("PIPEDA basics", "profile")

    assert len(retriever.queries) == 1
    assert result.intent == "question"


def test_answer_ignores_documents_for_non_question_intents():
    chain, _, model = build_chain()
    result = chain.answer("hello", "p", "", [make_doc()], intent="smalltalk")
    assert result.sources == []
    assert "Predictive policing is" not in model.answer_prompts[0]


def test_summary_failure_does_not_break_a_turn():
    chain, _, model = build_chain(label="smalltalk")

    def broken():
        raise ConnectionError("db down")

    chain._summary_provider = KnowledgeSummaryProvider(broken)
    result = chain.invoke("hello", "profile")
    assert result.intent == "smalltalk"
    assert "curated collection" in model.answer_prompts[0]


def test_curly_braces_in_profile_do_not_break_invoke():
    chain, _, model = build_chain(docs=[make_doc()])
    result = chain.invoke(
        "What does the literature say about predictive policing and community trust?",
        'profile {"json": true} {question}',
        "mem {x}",
    )
    assert result.answer == "fake answer"
    assert '{"json": true} {question}' in model.answer_prompts[0]


def test_invalid_citations_are_removed_and_unverified_answers_flagged():
    chain, _, model = build_chain(docs=[make_doc()])
    model.answer = "Policing uses data [1] and more [7]."
    result = chain.invoke("What does the literature say about predictive policing?", "profile")
    assert result.answer == "Policing uses data [1] and more."
    assert not result.unverified

    model.answer = "No citations here."
    result = chain.invoke("What does the literature say about predictive policing?", "profile")
    assert result.unverified


def test_reasoning_leak_is_replaced_by_the_safe_message():
    chain, _, model = build_chain(docs=[make_doc()])
    model.answer = "<|channel|>analysis<|message|>thinking..."
    result = chain.invoke("What does the literature say about predictive policing?", "profile")
    assert result.answer == SAFE_FALLBACK
    assert result.sources == []


def test_truncated_answer_is_replaced_by_the_safe_message():
    chain, _, model = build_chain(docs=[make_doc()])

    def truncated(messages, *, role="answer", **_):
        if role == "router":
            return json.dumps({"intent": "question", "search_query": ""})
        raise LLMTruncated("partial")

    model.complete = truncated
    result = chain.invoke("What does the literature say about predictive policing?", "profile")
    assert result.answer == SAFE_FALLBACK


def test_missing_summary_provider_attribute_degrades():
    chain, _, _ = build_chain(label="smalltalk")
    del chain._summary_provider
    assert chain.invoke("hi", "p").intent == "smalltalk"


def test_rag_result_defaults_to_question():
    assert RAGResult(answer="a", sources=[]).intent == "question"
