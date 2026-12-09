"""Data model for conversational memory.

Pure, serializable data structures — no LangChain or LLM logic lives here.
A :class:`MemoryState` is the persistent snapshot of one conversation's
memory. It maps 1-to-1 to a document you would store in MongoDB (or any DB):

    state = MemoryState(summary="...", buffer=[MessageRecord(...)])
    doc   = state.to_dict()                # -> JSON-safe dict for the database
    state = MemoryState.from_dict(doc)     # <- restore it later
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Rough token budget used by :class:`~src.core.memory.service.MemoryService`
# when it prunes old turns into the running summary.
MAX_MEMORY_TOKENS = 2000


@dataclass
class MessageRecord:
    """A single buffered message in a conversation's memory.

    ``role`` is one of ``"user"`` / ``"assistant"`` — the same values the
    ``messages`` collection already uses, so it round-trips cleanly.
    """

    role: str = "user"
    content: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> MessageRecord:
        data = data or {}
        return cls(
            role=str(data.get("role", "user")),
            content=str(data.get("content", "")),
        )


@dataclass
class MemoryState:
    """Serializable snapshot of a conversation's memory.

    Mirrors the internals of LangChain's ``ConversationSummaryBufferMemory``:
    a running summary plus the most recent messages kept in their raw form.
    """

    summary: str = ""
    buffer: list[MessageRecord] = field(default_factory=list)
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "buffer": [msg.to_dict() for msg in self.buffer],
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> MemoryState:
        data = data or {}
        raw_buffer = data.get("buffer") or []
        return cls(
            summary=str(data.get("summary", "") or ""),
            buffer=[MessageRecord.from_dict(m) for m in raw_buffer if isinstance(m, dict)],
            updated_at=str(data.get("updated_at", "") or ""),
        )
