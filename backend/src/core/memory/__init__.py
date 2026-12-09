"""Conversational memory.

Split into two layers:

- ``data``   — pure dataclasses (:class:`MemoryState`) for persistence / DB work
- ``service`` — :class:`MemoryService`, a wrapper around LangChain's native
  ``ConversationSummaryBufferMemory`` (buffers recent turns and rolls older
  ones into a running summary once a token budget is exceeded).

Example
-------
    memory = MemoryService()
    memory.add_turn("What is X?", "X is ...")
    context = memory.context()                    # inject into the RAG prompt

    state = memory.state()                        # persist to the database
    restored = MemoryService.from_state(state)    # ... and rebuild it later
"""

from src.core.memory.data import MAX_MEMORY_TOKENS, MemoryState, MessageRecord
from src.core.memory.service import MemoryService

__all__ = [
    "MAX_MEMORY_TOKENS",
    "MemoryState",
    "MessageRecord",
    "MemoryService",
]
