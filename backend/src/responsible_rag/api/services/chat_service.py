"""Conversation CRUD and per-turn memory orchestration for the chat route."""

from dataclasses import dataclass
from datetime import UTC, datetime

from responsible_rag.api.errors import NotFoundError
from responsible_rag.api.mappers.chat import (
    conversation_to_list_item,
    conversation_to_response,
    message_to_response,
)
from responsible_rag.data.conversations import ConversationRepository, MessageRepository
from responsible_rag.data.feedback import FeedbackRepository
from responsible_rag.data.users import ProfileRepository
from responsible_rag.rag.memory import (
    DEFAULT_WINDOW_TOKENS,
    MemoryAgent,
    build_memory_context,
    init_memory,
    roll_window,
    update_memory_window,
)
from responsible_rag.rag.profile_prompt import build_profile_prompt

TITLE_FROM_QUESTION_LENGTH = 80
LAST_MESSAGE_PREVIEW_LENGTH = 100
DEFAULT_HISTORY_LIMIT = 60


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class ChatTurn:
    """State captured before invoking the RAG chain for one exchange."""

    user_id: str
    conversation_id: str
    memory: dict
    memory_context: str
    prior_message_count: int


class ChatService:
    """Owns conversation lifecycle, message persistence, and memory refresh."""

    def __init__(
        self,
        *,
        conversations: ConversationRepository,
        messages: MessageRepository,
        profiles: ProfileRepository,
        feedback: FeedbackRepository,
        memory_agent: MemoryAgent,
        ephemeral_ttl_seconds: int | None = None,
        memory_window_tokens: int = DEFAULT_WINDOW_TOKENS,
        history_limit: int = DEFAULT_HISTORY_LIMIT,
    ) -> None:
        self._conversations = conversations
        self._messages = messages
        self._profiles = profiles
        self._feedback = feedback
        # Set for users without chat-history consent: items then expire (ttl).
        self._ttl = ephemeral_ttl_seconds
        self._memory_agent = memory_agent
        self._memory_window_tokens = memory_window_tokens
        self._history_limit = history_limit

    # ── Conversations ─────────────────────────────────────────────────────────

    def list_conversations(
        self, user_id: str, limit: int = 20, cursor: str | None = None
    ) -> dict:
        items, next_cursor = self._conversations.list_for_user(user_id, limit=limit, cursor=cursor)
        return {
            "conversations": [conversation_to_list_item(doc) for doc in items],
            "next_cursor": next_cursor,
            "limit": limit,
        }

    def create_conversation(self, user_id: str, title: str | None, profile_key: str | None) -> dict:
        now = _now()
        doc = {
            "user_id": user_id,
            "title": title or "New conversation",
            "profile_key": profile_key,
            "message_count": 0,
            "last_message": None,
            "last_message_at": None,
            "created_at": now,
            "updated_at": now,
        }
        return conversation_to_response(self._conversations.create(doc, ttl_seconds=self._ttl))

    def get_conversation(self, user_id: str, conversation_id: str) -> dict:
        conversation = self._conversations.require_owned(conversation_id, user_id)
        messages, next_cursor = self._messages.list_for_conversation(conversation_id)
        return conversation_to_response(conversation, messages, next_cursor)

    def rename_conversation(self, user_id: str, conversation_id: str, title: str) -> dict:
        return conversation_to_response(self._conversations.rename(conversation_id, user_id, title))

    def delete_conversation(self, user_id: str, conversation_id: str) -> None:
        if not self._conversations.delete(conversation_id, user_id):
            raise NotFoundError("Conversation not found")
        self._messages.delete_for_conversation(conversation_id)
        self._feedback.delete_for_conversation(conversation_id)

    def list_messages(
        self, user_id: str, conversation_id: str, limit: int = 50, cursor: str | None = None
    ) -> dict:
        self._conversations.require_owned(conversation_id, user_id)
        items, next_cursor = self._messages.list_for_conversation(
            conversation_id, limit=limit, cursor=cursor
        )
        return {
            "messages": [message_to_response(doc) for doc in items],
            "next_cursor": next_cursor,
        }

    def audience_prompt(self, user_id: str, generator) -> str:
        """The user's audience prompt, generated once per profile and stored on the user."""
        profile, stored = self._profiles.get_with_prompt(user_id)
        return build_profile_prompt(
            profile,
            generator,
            stored,
            save=lambda record: self._profiles.save_prompt(user_id, record),
        )

    # ── Turn lifecycle ────────────────────────────────────────────────────────

    def begin_turn(
        self,
        user_id: str,
        *,
        question: str,
        profile_key: str | None,
        conversation_id: str | None,
    ) -> ChatTurn:
        """Resolve the conversation, persist the question, and build memory context."""
        now = _now()
        if conversation_id:
            conversation = self._conversations.require_owned(conversation_id, user_id)
        else:
            conversation = self._conversations.create(
                self._new_conversation_doc(user_id, question, profile_key, now),
                ttl_seconds=self._ttl,
            )

        resolved_id = conversation["conversation_id"]
        self._messages.add(
            {
                "conversation_id": resolved_id,
                "role": "user",
                "content": question,
                "citations": [],
                "is_streaming": False,
                "created_at": now,
            },
            ttl_seconds=self._ttl,
        )

        memory = conversation.get("memory") or init_memory(now)
        # Render the current token window for the prompt. Overflow is folded
        # into the summary at the end of the turn, once the answer exists.
        window, _, _ = roll_window(
            self._messages.recent_for_conversation(resolved_id, self._history_limit),
            self._memory_window_tokens,
        )
        return ChatTurn(
            user_id=user_id,
            conversation_id=resolved_id,
            memory=memory,
            memory_context=build_memory_context(memory, window),
            # Read from the conversation item rather than counting messages.
            prior_message_count=conversation.get("message_count", 0),
        )

    def finish_turn(
        self,
        turn: ChatTurn,
        *,
        question: str,
        answer: str,
        citations: list[dict],
        trace: dict | None = None,
        unverified: bool = False,
    ) -> str:
        """Persist the answer (and its turn trace), roll the memory window, return the message id."""
        message = {
            "conversation_id": turn.conversation_id,
            "role": "assistant",
            "content": answer,
            "citations": citations,
            "unverified": unverified,
            "is_streaming": False,
            "created_at": _now(),
        }
        if trace is not None:
            # user_id lets admin review apply the owner's research consent (§8.1).
            message.update(trace=trace, user_id=turn.user_id)
        message_id = self._messages.add(message, ttl_seconds=self._ttl)

        # +2 for the question and answer of this turn, which are not yet counted.
        total_turns = turn.prior_message_count + 2
        memory, _ = update_memory_window(
            self._messages.recent_for_conversation(turn.conversation_id, self._history_limit),
            turn.memory,
            agent=self._memory_agent,
            now=_now(),
            total_turn_count=total_turns,
            max_tokens=self._memory_window_tokens,
        )

        self._conversations.record_turn(
            turn.user_id,
            turn.conversation_id,
            memory=memory,
            last_message=answer[:LAST_MESSAGE_PREVIEW_LENGTH],
        )
        return message_id

    @staticmethod
    def _new_conversation_doc(
        user_id: str, question: str, profile_key: str | None, now: str
    ) -> dict:
        title = question[:TITLE_FROM_QUESTION_LENGTH]
        if len(question) > TITLE_FROM_QUESTION_LENGTH:
            title += "..."
        return {
            "user_id": user_id,
            "title": title,
            "profile_key": profile_key,
            "message_count": 0,
            "last_message": None,
            "last_message_at": None,
            "created_at": now,
            "updated_at": now,
            "memory": init_memory(now),
        }
