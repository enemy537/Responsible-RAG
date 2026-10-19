"""Tests for the chat guide: LLM routing, knowledge summary, starters, prompts."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from src.core import chat_guide
from src.core.chat_guide import (
    DECLINE_PROMPT,
    GROUNDED_PROMPT,
    META_PROMPT,
    SMALLTALK_PROMPT,
    STATIC_STARTERS,
    KnowledgeSummary,
    KnowledgeSummaryProvider,
    Route,
    build_prompt_payload,
    build_summary,
    parse_route,
    prompt_for,
    route_message,
    starter_questions,
)

# ── Fakes ─────────────────────────────────────────────────────────────────────


class FakeLLM:
    """Runnable stand-in for the router model; records every call."""

    def __init__(self, reply="question", exc: Exception | None = None) -> None:
        self.calls: list[str] = []
        self._reply = reply
        self._exc = exc
        self.runnable = RunnableLambda(self._call)

    def _call(self, prompt_value):
        self.calls.append(prompt_value.to_string())
        if self._exc:
            raise self._exc
        if isinstance(self._reply, AIMessage):
            return self._reply
        return AIMessage(content=self._reply)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# ── LLM routing ───────────────────────────────────────────────────────────────


class TestParseRoute:
    @pytest.mark.parametrize("intent", ["meta", "smalltalk"])
    def test_non_question_intents_keep_the_message(self, intent):
        raw = AIMessage(content=f'{{"intent": "{intent}", "search_query": ""}}')
        assert parse_route(raw, "salut") == Route(intent, "salut")

    def test_question_uses_rewritten_query(self):
        raw = AIMessage(content='{"intent": "question", "search_query": "facial recognition in Canada"}')
        assert parse_route(raw, "and in Canada?") == Route("question", "facial recognition in Canada")

    def test_json_inside_code_fence_and_case_are_tolerated(self):
        raw = AIMessage(content='```json\n{"intent": "META", "search_query": ""}\n```')
        assert parse_route(raw, "x").intent == "meta"

    def test_content_blocks_are_read(self):
        raw = AIMessage(content=[{"type": "text", "text": '{"intent": "smalltalk"}'}])
        assert parse_route(raw, "hey").intent == "smalltalk"

    def test_plain_string_reply_is_accepted(self):
        assert parse_route('{"intent": "meta"}', "x").intent == "meta"

    @pytest.mark.parametrize(
        "reply",
        ["", "meta", "banana", "{not json}", "[1, 2]", '{"intent": "weather"}', '{"search_query": "x"}'],
    )
    def test_unclear_replies_fall_back_to_the_raw_question(self, reply):
        assert parse_route(AIMessage(content=reply), "PIPEDA basics") == Route("question", "PIPEDA basics")

    @pytest.mark.parametrize("query", ["", "   ", None, "x" * (chat_guide.MAX_SEARCH_QUERY_CHARS + 1)])
    def test_missing_or_runaway_query_falls_back_to_the_message(self, query):
        raw = AIMessage(content=json.dumps({"intent": "question", "search_query": query}))
        assert parse_route(raw, "what is AIDA?") == Route("question", "what is AIDA?")


class TestRouteMessage:
    def test_one_call_with_message_and_memory(self):
        llm = FakeLLM('{"intent": "question", "search_query": "AIDA obligations"}')
        route = route_message("what does it require?", "Recent conversation:\nuser: what is AIDA?", llm.runnable)
        assert route == Route("question", "AIDA obligations")
        assert len(llm.calls) == 1
        assert "what does it require?" in llm.calls[0]
        assert "user: what is AIDA?" in llm.calls[0]

    def test_empty_memory_is_marked(self):
        llm = FakeLLM('{"intent": "meta"}')
        route_message("what can you do?", "", llm.runnable)
        assert "(none)" in llm.calls[0]

    def test_no_llm_is_a_question_with_the_raw_text(self):
        assert route_message("hi") == Route("question", "hi")

    @pytest.mark.parametrize("text", ["", "   "])
    def test_blank_message_spends_no_call(self, text):
        llm = FakeLLM('{"intent": "meta"}')
        assert route_message(text, "", llm.runnable).intent == "question"
        assert llm.calls == []

    def test_exception_is_a_question_with_the_raw_text(self):
        llm = FakeLLM(exc=RuntimeError("boom"))
        assert route_message("PIPEDA basics", "", llm.runnable) == Route("question", "PIPEDA basics")
        assert len(llm.calls) == 1

    def test_braces_in_message_and_memory_are_safe(self):
        llm = FakeLLM('{"intent": "question"}')
        route = route_message("what is {x}?", "facts: {a: 1}", llm.runnable)
        assert route == Route("question", "what is {x}?")
        assert "{a: 1}" in llm.calls[0]


# ── build_summary ─────────────────────────────────────────────────────────────


def src(title, tags=(), status="indexed", source_type="pdf"):
    return {"title": title, "tags": list(tags), "status": status, "source_type": source_type}


class TestBuildSummary:
    def test_empty_input(self):
        summary = build_summary([])
        assert summary.is_empty
        assert summary.tags == [] and summary.titles == []
        assert summary.total_sources == 0

    def test_only_indexed_sources_count(self):
        summary = build_summary(
            [
                src("A", ["ai"]),
                src("B", ["secret"], status="processing"),
                src("C", ["secret"], status="error"),
            ]
        )
        assert summary.total_sources == 1
        assert summary.titles == ["A"]
        assert summary.tags == ["ai"]

    def test_missing_status_counts_as_indexed(self):
        source = {"title": "Legacy", "tags": ["x"]}
        assert build_summary([source]).total_sources == 1

    def test_blank_status_counts_as_indexed_like_get_stats(self):
        assert build_summary([{"title": "Legacy", "tags": ["x"], "status": ""}]).total_sources == 1

    def test_tags_ordered_by_frequency_then_alpha_and_case_folded(self):
        summary = build_summary(
            [
                src("1", ["Privacy", "bias"]),
                src("2", ["privacy", "ai"]),
                src("3", ["privacy", "ai"]),
                src("4", ["  ", "zeta"]),
            ]
        )
        assert summary.tags == ["privacy", "ai", "bias", "zeta"]

    def test_tag_limit(self):
        sources = [src(f"t{i}", [f"tag{i:03d}"]) for i in range(60)]
        assert len(build_summary(sources).tags) == chat_guide.MAX_TAGS

    def test_title_dedupe_sort_and_limit(self):
        sources = [src("Dup"), src("Dup"), src("  Dup  ")] + [src(f"Doc {i:03d}") for i in range(40)]
        titles = build_summary(sources).titles
        assert len(titles) == chat_guide.MAX_TITLES
        assert titles.count("Dup") <= 1
        assert titles == sorted(titles)

    def test_blank_titles_and_none_tags_ignored(self):
        summary = build_summary([{"title": "  ", "tags": None, "status": "indexed"}])
        assert summary.titles == []
        assert summary.tags == []
        assert summary.total_sources == 1

    def test_source_types_counted(self):
        summary = build_summary([src("a", source_type="pdf"), src("b", source_type="webpage"), src("c")])
        assert summary.source_types == {"pdf": 2, "webpage": 1}

    def test_describe(self):
        assert "curated collection" in KnowledgeSummary().describe()
        text = build_summary([src("Paper A", ["privacy"])]).describe()
        assert "1 indexed sources" in text and "privacy" in text and "Paper A" in text


# ── KnowledgeSummaryProvider ──────────────────────────────────────────────────


class TestProvider:
    @staticmethod
    def make(loader, ttl=300.0):
        clock = Clock()
        return KnowledgeSummaryProvider(loader, ttl_seconds=ttl, clock=clock), clock

    def test_caches_within_ttl(self):
        calls = []

        def loader():
            calls.append(1)
            return KnowledgeSummary(total_sources=len(calls), tags=["a"])

        provider, clock = self.make(loader)
        first = provider.get()
        clock.now += 299
        assert provider.get() is first
        provider.starters()
        assert len(calls) == 1

    def test_refreshes_after_ttl(self):
        calls = []

        def loader():
            calls.append(1)
            return KnowledgeSummary(total_sources=len(calls), tags=["a"])

        provider, clock = self.make(loader)
        provider.get()
        clock.now += 301
        assert provider.get().total_sources == 2

    def test_invalidate_forces_reload(self):
        calls = []
        provider, _ = self.make(lambda: calls.append(1) or KnowledgeSummary(tags=["a"]))
        provider.get()
        provider.invalidate()
        provider.get()
        assert len(calls) == 2

    def test_loader_error_on_first_load_gives_empty_summary(self):
        def loader():
            raise ConnectionError("qdrant down")

        provider, _ = self.make(loader)
        summary = provider.get()
        assert summary.is_empty
        assert len(provider.starters()) == 4

    def test_error_falls_back_to_last_good_summary(self):
        state = {"fail": False}
        good = KnowledgeSummary(total_sources=3, tags=["privacy"])

        def loader():
            if state["fail"]:
                raise RuntimeError("blip")
            return good

        provider, clock = self.make(loader)
        assert provider.get() is good
        state["fail"] = True
        clock.now += 301
        assert provider.get() is good

    def test_retries_after_error_ttl(self):
        calls = []
        state = {"fail": True}
        good = KnowledgeSummary(total_sources=2, tags=["x"])

        def loader():
            calls.append(1)
            if state["fail"]:
                raise RuntimeError("down")
            return good

        provider, clock = self.make(loader)
        assert provider.get().is_empty
        clock.now += 10  # inside the error TTL: no retry
        provider.get()
        assert len(calls) == 1
        state["fail"] = False
        clock.now += chat_guide.SUMMARY_ERROR_TTL_SECONDS
        assert provider.get() is good
        assert len(calls) == 2

    def test_error_ttl_never_exceeds_configured_ttl(self):
        calls = []

        def loader():
            calls.append(1)
            raise RuntimeError("down")

        provider, clock = self.make(loader, ttl=5.0)
        provider.get()
        clock.now += 5
        provider.get()
        assert len(calls) == 2

    def test_starters_follow_the_summary(self):
        provider, _ = self.make(lambda: KnowledgeSummary(total_sources=1, tags=["privacy"]))
        assert any("privacy" in s for s in provider.starters())


# ── Starter questions ─────────────────────────────────────────────────────────

SUMMARIES = [
    KnowledgeSummary(),
    KnowledgeSummary(total_sources=1, tags=["privacy"]),
    KnowledgeSummary(total_sources=2, tags=["a", "b"], titles=["T1"]),
    KnowledgeSummary(total_sources=9, tags=["a", "b", "c", "d", "e"], titles=["T1", "T2"]),
    KnowledgeSummary(total_sources=1, titles=["Only a title"]),
    KnowledgeSummary(total_sources=1, tags=["same", "same"], titles=["x"]),
]


class TestStarters:
    @pytest.mark.parametrize("summary", SUMMARIES)
    def test_exactly_four_clean_unique_strings(self, summary):
        starters = starter_questions(summary)
        assert len(starters) == 4
        assert all(isinstance(s, str) and s.strip() for s in starters)
        assert len(set(starters)) == 4

    def test_empty_summary_uses_static_fallback(self):
        assert starter_questions(KnowledgeSummary()) == list(STATIC_STARTERS)

    def test_static_fallback_has_four_distinct(self):
        assert len(set(STATIC_STARTERS)) == len(STATIC_STARTERS) == 4

    def test_uses_tags_but_not_titles(self):
        # A single paper's title makes a poor first question.
        starters = starter_questions(KnowledgeSummary(total_sources=2, tags=["privacy", "bias"], titles=["My Report"]))
        assert "privacy" in starters[0]
        assert "bias" in starters[1]
        assert not any("My Report" in s for s in starters)

    def test_tags_keep_their_most_common_spelling(self):
        summary = build_summary([src("1", ["Trustworthy AI"]), src("2", ["Trustworthy AI"]), src("3", ["trustworthy ai"])])
        assert summary.tags == ["Trustworthy AI"]

    def test_titles_are_spread_across_the_catalogue(self):
        sources = [{"title": f"T{i:03d}", "tags": []} for i in range(60)]
        titles = build_summary(sources).titles
        assert titles[0] == "T000"
        assert titles[-1] >= "T045"  # not just the alphabetical head


class TestDeclinePrompt:
    def test_allows_follow_ups_from_conversation_memory(self):
        human = chat_guide.DECLINE_PROMPT.messages[1].prompt.template
        assert "follow-up about the conversation" in human
        assert "without adding new facts" in human

    def test_deterministic(self):
        s = SUMMARIES[3]
        assert starter_questions(s) == starter_questions(s)


# ── Prompts ───────────────────────────────────────────────────────────────────


def roles(prompt):
    return [m.type if hasattr(m, "type") else type(m).__name__ for m in prompt.messages]


def render(prompt, **overrides):
    payload = build_prompt_payload(
        question=overrides.get("question", "Q?"),
        group_prompt=overrides.get("group_prompt", "PROFILE"),
        memory_context=overrides.get("memory_context", "MEMORY"),
        documents_text=overrides.get("documents_text", "[1]: Title\nbody"),
        summary=overrides.get("summary", KnowledgeSummary()),
    )
    return prompt.format_messages(**payload)


class TestPrompts:
    def test_grounded_structure_and_guarantees(self):
        system, human = render(GROUNDED_PROMPT)
        assert system.type == "system" and human.type == "human"
        assert "ONLY on the following context" in human.content
        assert "do NOT fabricate" in human.content
        assert "[1]: Title" in human.content
        assert "[n]" in system.content

    def test_decline_forbids_general_knowledge_and_has_no_context(self):
        _, human = render(DECLINE_PROMPT, documents_text="SHOULD-NOT-APPEAR")
        text = human.content.lower()
        assert "will not answer from general knowledge" in text
        assert "no verified" in text
        assert "should-not-appear" not in text
        assert "based only on the following context" not in text

    @pytest.mark.parametrize(
        ("intent", "has_docs", "expected"),
        [
            ("meta", True, META_PROMPT),
            ("meta", False, META_PROMPT),
            ("smalltalk", True, SMALLTALK_PROMPT),
            ("smalltalk", False, SMALLTALK_PROMPT),
            ("question", True, GROUNDED_PROMPT),
            ("question", False, DECLINE_PROMPT),
        ],
    )
    def test_prompt_for(self, intent, has_docs, expected):
        assert prompt_for(intent, has_docs) is expected

    @pytest.mark.parametrize("prompt", [GROUNDED_PROMPT, DECLINE_PROMPT, META_PROMPT, SMALLTALK_PROMPT])
    def test_profile_in_system_memory_in_human(self, prompt):
        system, human = render(prompt, group_prompt="PROFILE-TEXT", memory_context="MEMORY-TEXT")
        assert "PROFILE-TEXT" in system.content
        assert "PROFILE-TEXT" not in human.content
        assert "MEMORY-TEXT" in human.content
        assert "MEMORY-TEXT" not in system.content

    @pytest.mark.parametrize("prompt", [GROUNDED_PROMPT, DECLINE_PROMPT, META_PROMPT, SMALLTALK_PROMPT])
    def test_curly_braces_do_not_break_formatting(self, prompt):
        summary = KnowledgeSummary(total_sources=1, tags=["{tag}", "{{x}}"], titles=["Title {0} {name}"])
        system, human = render(
            prompt,
            group_prompt='Use JSON like {"a": 1} and {question}',
            memory_context="{memory_context} {",
            documents_text="doc {context} }",
            question="what is {this}?",
            summary=summary,
        )
        assert '{"a": 1} and {question}' in system.content
        assert "Title {0} {name}" in system.content
        assert "{memory_context} {" in human.content
        assert "what is {this}?" in human.content

    def test_payload_keys(self):
        payload = build_prompt_payload(
            question="q", group_prompt="g", memory_context="m", documents_text="d", summary=KnowledgeSummary()
        )
        assert set(payload) == {"kb_overview", "group_of_people", "memory_context", "context", "question"}
