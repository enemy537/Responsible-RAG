"""Chat-history consent: users who decline get conversations that expire (ttl), not stored ones."""

import time

import pytest

from responsible_rag.api.deps import (
    get_chat_service,
    get_consent_repository,
    get_conversation_repository,
    get_feedback_repository,
    get_message_repository,
    get_profile_repository,
    get_user_repository,
)
from responsible_rag.api.errors import NotFoundError


def make_user(consent: dict | None = None) -> str:
    user = get_user_repository().insert({"email": f"u{time.time_ns()}@example.com"})
    if consent is not None:
        get_consent_repository().upsert(user["user_id"], consent)
    return user["user_id"]


def build_service(user_id: str):
    return get_chat_service(
        conversations=get_conversation_repository(),
        messages=get_message_repository(),
        profiles=get_profile_repository(),
        feedback=get_feedback_repository(),
        consent=get_consent_repository(),
        current_user={"sub": user_id},
    )


class TestChatHistoryConsentFlag:
    def test_defaults_to_allowed_when_the_flag_is_absent(self, ddb):
        user_id = make_user({"profile_mode": "full"})

        assert get_consent_repository().has_chat_history_consent(user_id) is True

    def test_respects_an_explicit_denial(self, ddb):
        user_id = make_user({"chat_history_consent": False})

        assert get_consent_repository().has_chat_history_consent(user_id) is False

    def test_default_can_be_overridden(self, ddb):
        user_id = make_user({})

        assert get_consent_repository().has_chat_history_consent(user_id, default=False) is False

    def test_missing_consent_record_uses_the_default(self, ddb):
        assert get_consent_repository().has_chat_history_consent("nobody")


class TestTtlForDeclinedHistory:
    def test_consent_off_sets_a_ttl_about_an_hour_out(self, ddb):
        user_id = make_user({"chat_history_consent": False})
        service = build_service(user_id)

        turn = service.begin_turn(
            user_id, question="A private question", profile_key=None, conversation_id=None
        )
        service.finish_turn(turn, question="q", answer="A private answer", citations=[])

        conversation = get_conversation_repository().require_owned(turn.conversation_id, user_id)
        assert 3500 < conversation["ttl"] - time.time() <= 3600
        messages, _ = get_message_repository().list_for_conversation(turn.conversation_id)
        assert len(messages) == 2
        assert all(3500 < message["ttl"] - time.time() <= 3600 for message in messages)

    def test_consent_on_stores_without_a_ttl(self, ddb):
        user_id = make_user({"chat_history_consent": True})
        service = build_service(user_id)

        turn = service.begin_turn(user_id, question="Hi", profile_key=None, conversation_id=None)
        service.finish_turn(turn, question="Hi", answer="Hello", citations=[])

        assert "ttl" not in get_conversation_repository().require_owned(
            turn.conversation_id, user_id
        )
        messages, _ = get_message_repository().list_for_conversation(turn.conversation_id)
        assert all("ttl" not in message for message in messages)

    def test_expired_conversations_are_hidden_before_dynamodb_reaps_them(self, ddb):
        user_id = make_user({"chat_history_consent": False})
        service = build_service(user_id)
        turn = service.begin_turn(user_id, question="Hi", profile_key=None, conversation_id=None)
        service.finish_turn(turn, question="Hi", answer="Hello", citations=[])

        past = int(time.time()) - 10
        conversations = get_conversation_repository()
        conversations._table.update_item(
            Key={"user_id": user_id, "conversation_id": turn.conversation_id},
            UpdateExpression="SET #t = :t",
            ExpressionAttributeNames={"#t": "ttl"},
            ExpressionAttributeValues={":t": past},
        )

        assert service.list_conversations(user_id)["conversations"] == []
        with pytest.raises(NotFoundError):
            service.get_conversation(user_id, turn.conversation_id)

    def test_declined_history_supports_a_second_turn(self, ddb):
        user_id = make_user({"chat_history_consent": False})
        service = build_service(user_id)

        first = service.begin_turn(user_id, question="First", profile_key=None, conversation_id=None)
        service.finish_turn(first, question="First", answer="One", citations=[])
        second = service.begin_turn(
            user_id, question="Second", profile_key=None, conversation_id=first.conversation_id
        )
        service.finish_turn(second, question="Second", answer="Two", citations=[])

        assert second.conversation_id == first.conversation_id
        assert second.prior_message_count == 2
        page = service.list_messages(user_id, first.conversation_id)
        assert [m["content"] for m in page["messages"]] == ["First", "One", "Second", "Two"]

    def test_users_cannot_see_each_others_conversations(self, ddb):
        owner, other = make_user({}), make_user({})
        service = build_service(owner)
        turn = service.begin_turn(owner, question="Mine", profile_key=None, conversation_id=None)
        service.finish_turn(turn, question="Mine", answer="Answer", citations=[])

        assert len(service.list_conversations(owner)["conversations"]) == 1
        assert build_service(other).list_conversations(other)["conversations"] == []
        with pytest.raises(NotFoundError):
            build_service(other).get_conversation(other, turn.conversation_id)
