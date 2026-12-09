"""Object layer for conversational memory.

Wraps LangChain's native ``ConversationSummaryBufferMemory`` so we don't
re-implement summarisation or token-based pruning ourselves. The only custom
piece is a cheap local token estimator, because ``ChatDeepSeek`` does not
implement ``get_num_tokens_from_messages()`` which the native ``prune()``
calls.

The object is intentionally small and database-friendly:

    memory = MemoryService()
    memory.add_turn("What is X?", "X is ...")
    context = memory.context()               # string for the RAG prompt

    state = memory.state()                   # -> MemoryState (persist this)
    memory = MemoryService.from_state(state) # <- rebuild from the database

Persistence itself is left to the caller: save ``state.to_dict()`` into the
conversation document and restore with ``MemoryState.from_dict(...)``.
"""

from __future__ import annotations

import warnings
from typing import Any

from langchain.chat_models import init_chat_model
from langchain_classic.chains.conversation.memory import ConversationSummaryBufferMemory
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from src.core.config import get_settings
from src.core.memory.data import MAX_MEMORY_TOKENS, MemoryState, MessageRecord

# Rough estimate: ~4 characters per token plus one token of overhead per message.
_CHARS_PER_TOKEN = 4

# Maps our stored roles to LangChain message classes.
_ROLE_TO_MESSAGE: dict[str, type[BaseMessage]] = {
    "user": HumanMessage,
    "assistant": AIMessage,
}

_default_llm: Any = None


def _estimate_tokens(messages: list[BaseMessage]) -> int:
    """Local token estimate so the native memory can prune without the LLM."""
    chars = sum(len(getattr(m, "content", "") or "") for m in messages)
    return chars // _CHARS_PER_TOKEN + len(messages)


def _get_default_llm() -> Any:
    """Build (and cache) the chat model used for summarisation.

    Constructed lazily so importing this module never requires credentials;
    the value is cached so chat routes don't rebuild the client per request.
    """
    global _default_llm
    if _default_llm is None:
        settings = get_settings()
        _default_llm = init_chat_model(
            model=settings.llm_model,
            temperature=settings.llm_temperature,
        )
    return _default_llm


class MemoryService:
    """Thin, database-friendly wrapper around ``ConversationSummaryBufferMemory``."""

    def __init__(
        self,
        llm: Any | None = None,
        *,
        max_token_limit: int = MAX_MEMORY_TOKENS,
        memory_key: str = "memory_context",
    ) -> None:
        self._max_token_limit = max_token_limit
        self._memory_key = memory_key
        with warnings.catch_warnings():
            # The class is deprecated upstream (moved to langchain-classic);
            # silence the noisy warning at construction time only.
            warnings.filterwarnings(
                "ignore",
                message=r"The class `ConversationSummaryBufferMemory`.*",
            )
            self._memory = ConversationSummaryBufferMemory(
                llm=llm if llm is not None else _get_default_llm(),
                max_token_limit=max_token_limit,
                memory_key=memory_key,
            )

    # ── write ────────────────────────────────────────────────────────────

    def add_turn(self, user_question: str, assistant_answer: str) -> None:
        """Record one exchange, pruning old turns into the running summary."""
        self._memory.chat_memory.add_user_message(user_question)
        self._memory.chat_memory.add_ai_message(assistant_answer)
        self._prune()

    def clear(self) -> None:
        self._memory.clear()

    def _prune(self) -> None:
        """Mirror the native ``prune()``: move old turns into the summary.

        Replicated as a small loop because ``ChatDeepSeek`` lacks
        ``get_num_tokens_from_messages`` which the built-in ``prune()`` calls.
        """
        if _estimate_tokens(self._memory.chat_memory.messages) <= self._max_token_limit:
            return
        pruned: list[BaseMessage] = []
        while (
            self._memory.chat_memory.messages
            and _estimate_tokens(self._memory.chat_memory.messages) > self._max_token_limit
        ):
            pruned.append(self._memory.chat_memory.messages.pop(0))
        self._memory.moving_summary_buffer = self._memory.predict_new_summary(
            pruned,
            self._memory.moving_summary_buffer,
        )

    # ── read ─────────────────────────────────────────────────────────────

    def context(self) -> str:
        """The memory text to inject into the RAG prompt."""
        return self._memory.load_memory_variables({})[self._memory_key]

    @property
    def summary(self) -> str:
        return self._memory.moving_summary_buffer

    # ── persistence ──────────────────────────────────────────────────────

    def state(self) -> MemoryState:
        """Snapshot the current memory into a serializable :class:`MemoryState`."""
        buffer = [
            MessageRecord(
                role="user" if isinstance(msg, HumanMessage) else "assistant",
                content=msg.content,
            )
            for msg in self._memory.chat_memory.messages
            if isinstance(msg, (HumanMessage, AIMessage))
        ]
        return MemoryState(summary=self._memory.moving_summary_buffer, buffer=buffer)

    @classmethod
    def from_state(cls, state: MemoryState, **kwargs: Any) -> MemoryService:
        """Rebuild a :class:`MemoryService` from a previously saved state.

        ``kwargs`` are forwarded to :meth:`__init__` (e.g. ``llm`` or
        ``max_token_limit``).
        """
        service = cls(**kwargs)
        service._memory.moving_summary_buffer = state.summary
        service._memory.chat_memory.messages = [
            _ROLE_TO_MESSAGE.get(record.role, HumanMessage)(content=record.content)
            for record in state.buffer
        ]
        return service
