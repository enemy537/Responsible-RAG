"""Route tests for the chat guide: GET /chat/starters and the intent field on POST /chat."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.core.chat_guide import KnowledgeSummary, KnowledgeSummaryProvider
from src.core.rag_chain import RAGResult

_FAKE_USER = {"sub": "user-123", "email": "test@test.com", "role": "user"}


def _make_app():
    with patch("src.api.db.database.get_database", return_value=None), \
         patch("src.api.db.database.get_db", new_callable=AsyncMock, return_value=None), \
         patch("src.api.db.database.close_db"):
        from src.api import create_app

        return create_app()


def _fake_service():
    service = MagicMock()
    service.profile_doc.return_value = None
    service.begin_turn.return_value = SimpleNamespace(
        conversation_id="conv-1", memory={}, memory_context="", prior_message_count=0
    )
    service.finish_turn.return_value = "msg-1"
    return service


@pytest.fixture()
def app():
    application = _make_app()
    yield application
    application.dependency_overrides.clear()


@pytest.fixture()
def authed(app):
    from src.api.deps import (
        get_chat_service,
        get_profile_generator,
        get_rag_chain,
        get_summary_provider,
    )
    from src.api.security import get_current_user

    provider = KnowledgeSummaryProvider(
        lambda: KnowledgeSummary(total_sources=3, tags=["privacy", "bias"], titles=["Report X"])
    )
    state = SimpleNamespace(chain=MagicMock(), service=_fake_service(), provider=provider)
    app.dependency_overrides[get_summary_provider] = lambda: state.provider
    app.dependency_overrides[get_rag_chain] = lambda: state.chain
    app.dependency_overrides[get_chat_service] = lambda: state.service
    app.dependency_overrides[get_profile_generator] = lambda: MagicMock()
    app.dependency_overrides[get_current_user] = lambda: _FAKE_USER
    with TestClient(app) as client:
        state.client = client
        yield state


class TestStarters:
    def test_returns_four_strings(self, authed):
        resp = authed.client.get("/api/v1/chat/starters")
        assert resp.status_code == 200
        starters = resp.json()["starters"]
        assert len(starters) == 4
        assert all(isinstance(s, str) and s for s in starters)
        assert any("privacy" in s for s in starters)

    def test_empty_knowledge_base_uses_static_fallback(self, authed):
        authed.provider = KnowledgeSummaryProvider(KnowledgeSummary)
        starters = authed.client.get("/api/v1/chat/starters").json()["starters"]
        assert len(starters) == 4

    def test_loader_failure_still_returns_four(self, authed):
        def boom():
            raise ConnectionError("down")

        authed.provider = KnowledgeSummaryProvider(boom)
        resp = authed.client.get("/api/v1/chat/starters")
        assert resp.status_code == 200
        assert len(resp.json()["starters"]) == 4

    def test_not_shadowed_by_conversation_routes(self, authed):
        resp = authed.client.get("/api/v1/chat/starters")
        assert "conversations" not in resp.json()

    def test_requires_auth(self, app):
        from src.api.deps import get_summary_provider

        app.dependency_overrides[get_summary_provider] = lambda: KnowledgeSummaryProvider(KnowledgeSummary)
        with TestClient(app) as client:
            assert client.get("/api/v1/chat/starters").status_code in (401, 403)


class TestChatIntent:
    @pytest.mark.parametrize("intent", ["meta", "smalltalk", "question"])
    def test_response_includes_intent(self, authed, intent):
        authed.chain.invoke.return_value = RAGResult(answer="hello there", sources=[], intent=intent)
        with patch("src.api.routes.chat.build_profile_prompt", return_value="profile"):
            resp = authed.client.post("/api/v1/chat", json={"question": "hi"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["intent"] == intent
        assert body["answer"] == "hello there"
        assert body["sources"] == []
        assert body["conversation_id"] == "conv-1"
        assert body["message_id"] == "msg-1"

    def test_intent_defaults_to_question(self, authed):
        authed.chain.invoke.return_value = RAGResult(answer="a", sources=[])
        with patch("src.api.routes.chat.build_profile_prompt", return_value="profile"):
            resp = authed.client.post("/api/v1/chat", json={"question": "what is AI?"})
        assert resp.json()["intent"] == "question"

    def test_grounded_answer_keeps_citations(self, authed):
        source = {
            "source_id": "s1", "source_title": "Paper A", "source_type": "pdf",
            "authors": [], "excerpt": "text",
        }
        authed.chain.invoke.return_value = RAGResult(answer="a [1]", sources=[source], intent="question")
        with patch("src.api.routes.chat.build_profile_prompt", return_value="profile"):
            body = authed.client.post("/api/v1/chat", json={"question": "what is AI?"}).json()
        assert body["intent"] == "question"
        assert body["sources"][0]["source_title"] == "Paper A"
        assert body["sources"][0]["number"] == 1
