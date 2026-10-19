"""chat_guide.py — Intent routing, prompts, and knowledge summary for the chat.

The chat guides users instead of only answering corpus questions:

* :func:`route_message` asks the LLM, with the conversation memory, whether a
  message is ``meta`` (what can you do?), ``smalltalk`` (greetings, thanks) or
  a ``question``, and rewrites questions into a standalone search query.
* Every route shares one system message ("house rules") built from the audience
  profile and a compact :class:`KnowledgeSummary` of the knowledge base.
* :func:`starter_questions` derives example questions from that summary.

Curly braces in profile prompts or knowledge text must never be formatted into
a template string: they are always passed as template variables.
"""

import json
import logging
import re
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from langchain_core.prompts import ChatPromptTemplate

logger = logging.getLogger(__name__)

Intent = Literal["meta", "smalltalk", "question"]

SUMMARY_TTL_SECONDS = 300.0
#: Failed loads are retried sooner so a DB blip does not pin a stale summary.
SUMMARY_ERROR_TTL_SECONDS = 30.0
MAX_TAGS = 25
MAX_TITLES = 15
STARTER_COUNT = 4

STATIC_STARTERS: tuple[str, ...] = (
    "What is predictive policing and what are its risks?",
    "How does algorithmic bias affect people?",
    "What privacy rights apply to AI systems in Canada?",
    "What does responsible AI mean?",
)


# ── Intent routing ────────────────────────────────────────────────────────────

#: A rewritten query longer than this is treated as a bad rewrite.
MAX_SEARCH_QUERY_CHARS = 300


@dataclass(frozen=True)
class Route:
    """How to handle one message: its intent and what to search for."""

    intent: Intent
    #: Standalone retrieval query; the user's own words when not rewritten.
    search_query: str


_ROUTER_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You route messages sent to a research assistant that answers from a "
            "knowledge base on responsible AI, privacy, and related topics. The "
            "user may write in any language.\n\n"
            "Classify the latest message using the conversation memory:\n"
            "- meta: asks what the assistant is, what it can do or knows, or how "
            "to use it.\n"
            "- smalltalk: only a greeting, thanks, farewell or pleasantry, with no "
            "request for information.\n"
            "- question: anything else, including follow-ups on earlier answers "
            "and off-topic requests.\n"
            "If unsure, choose question.\n\n"
            "For a question, also write search_query: a standalone search query "
            "for the knowledge base. Resolve references to the conversation "
            "(\"that\", \"it\", \"and in Canada?\", \"simplify this\") into "
            "the topic they refer to, keep the user's key terms, write it in "
            "English, and add no facts. For meta and smalltalk, search_query "
            "is an empty string.\n\n"
            'Reply with JSON only: {{"intent": "...", "search_query": "..."}}',
        ),
        ("human", "Conversation memory:\n{memory_context}\n\nLatest message: {message}"),
    ]
)

_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def _reply_text(raw: object) -> str:
    """Text of an LLM reply, whether a string, a message, or content blocks."""
    content = getattr(raw, "content", raw)
    if isinstance(content, list):
        content = " ".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content)


def parse_route(raw: object, message: str) -> Route:
    """Map a raw router reply onto a :class:`Route`; anything unclear is a question."""
    fallback = Route("question", message)
    match = _JSON_OBJECT.search(_reply_text(raw))
    if not match:
        return fallback
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return fallback
    if not isinstance(data, dict):
        return fallback

    intent = str(data.get("intent", "")).strip().lower()
    if intent in ("meta", "smalltalk"):
        return Route(intent, message)  # type: ignore[arg-type]
    if intent != "question":
        return fallback
    query = str(data.get("search_query") or "").strip()
    if not query or len(query) > MAX_SEARCH_QUERY_CHARS:
        query = message
    return Route("question", query)


def route_message(message: str, memory_context: str = "", llm=None) -> Route:
    """Route *message* with one LLM call that sees the conversation memory.

    Blank input, a missing LLM, or any failure resolve to a question searched
    with the user's own words, so retrieval is the safe default.
    """
    if llm is None or not message.strip():
        return Route("question", message)
    try:
        reply = (_ROUTER_PROMPT | llm).invoke(
            {"message": message, "memory_context": memory_context or "(none)"}
        )
    except Exception:  # noqa: BLE001 - routing must never break a chat turn
        logger.warning("Message routing failed; treating as a question.", exc_info=True)
        return Route("question", message)
    return parse_route(reply, message)


# ── Knowledge summary ─────────────────────────────────────────────────────────


@dataclass
class KnowledgeSummary:
    """Compact description of what the knowledge base covers."""

    total_sources: int = 0
    tags: list[str] = field(default_factory=list)
    titles: list[str] = field(default_factory=list)
    source_types: dict[str, int] = field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return self.total_sources == 0 and not self.tags and not self.titles

    def describe(self) -> str:
        """Plain-text overview used inside prompts."""
        if self.is_empty:
            return (
                "The knowledge base is a curated collection of documents on "
                "responsible AI, privacy, and related topics."
            )
        parts = [f"The knowledge base holds {self.total_sources} indexed sources"]
        if self.source_types:
            kinds = ", ".join(f"{n} {k}" for k, n in sorted(self.source_types.items()))
            parts[0] += f" ({kinds})"
        parts[0] += "."
        if self.tags:
            parts.append("Main topics: " + ", ".join(self.tags) + ".")
        if self.titles:
            parts.append("Example documents: " + "; ".join(self.titles) + ".")
        return " ".join(parts)


def build_summary(sources: list[dict]) -> KnowledgeSummary:
    """Build a :class:`KnowledgeSummary` from source metadata dicts."""
    active = [s for s in sources if (s.get("status") or "indexed") == "indexed"]
    tag_counts: Counter[str] = Counter()
    tag_spellings: dict[str, Counter[str]] = {}
    type_counts: Counter[str] = Counter()
    titles: list[str] = []
    for source in active:
        for tag in source.get("tags") or []:
            tag = str(tag).strip()
            if tag:
                tag_counts[tag.lower()] += 1
                tag_spellings.setdefault(tag.lower(), Counter())[tag] += 1
        type_counts[str(source.get("source_type") or "document")] += 1
        title = str(source.get("title") or "").strip()
        if title:
            titles.append(title)
    ranked = sorted(tag_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    unique_titles = sorted(set(titles))
    if len(unique_titles) > MAX_TITLES:
        # An even spread across the catalogue, not its alphabetical head.
        n = len(unique_titles)
        unique_titles = [unique_titles[i * n // MAX_TITLES] for i in range(MAX_TITLES)]
    return KnowledgeSummary(
        total_sources=len(active),
        tags=[tag_spellings[tag].most_common(1)[0][0] for tag, _ in ranked[:MAX_TAGS]],
        titles=unique_titles,
        source_types=dict(type_counts),
    )


def load_summary_from_knowledge_base() -> KnowledgeSummary:
    """Default loader: summarise the shared knowledge base's sources."""
    from src.core.vector_store import get_shared_knowledge_base

    return build_summary(get_shared_knowledge_base().list_sources())


class KnowledgeSummaryProvider:
    """Thread-safe, TTL-cached access to the knowledge summary and starters.

    Never raises: a failing loader yields the last good summary, or an empty
    (generic) one, and is retried after a short back-off.
    """

    def __init__(
        self,
        loader: Callable[[], KnowledgeSummary] = load_summary_from_knowledge_base,
        ttl_seconds: float = SUMMARY_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._loader = loader
        self._ttl = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._summary: KnowledgeSummary | None = None
        self._starters: list[str] = []
        self._expires_at = 0.0

    def get(self) -> KnowledgeSummary:
        """Return the cached summary, refreshing it when the TTL elapsed."""
        with self._lock:
            if self._summary is None or self._clock() >= self._expires_at:
                self._refresh()
            assert self._summary is not None
            return self._summary

    def starters(self) -> list[str]:
        """Return the cached starter questions for the current summary."""
        self.get()
        with self._lock:
            return list(self._starters)

    def invalidate(self) -> None:
        """Drop the cache so the next call reloads."""
        with self._lock:
            self._expires_at = 0.0

    def _refresh(self) -> None:
        try:
            self._summary = self._loader()
            ttl = self._ttl
        except Exception:  # noqa: BLE001 - a chat turn must survive DB errors
            logger.warning("Could not load the knowledge summary.", exc_info=True)
            if self._summary is None:
                self._summary = KnowledgeSummary()
            ttl = min(SUMMARY_ERROR_TTL_SECONDS, self._ttl)
        self._starters = starter_questions(self._summary)
        self._expires_at = self._clock() + ttl


_provider: KnowledgeSummaryProvider | None = None
_provider_lock = threading.Lock()


def get_summary_provider() -> KnowledgeSummaryProvider:
    """Process-wide provider backed by the shared knowledge base."""
    global _provider
    with _provider_lock:
        if _provider is None:
            _provider = KnowledgeSummaryProvider()
        return _provider


# ── Starter questions ─────────────────────────────────────────────────────────

_TAG_TEMPLATES = (
    "What is {tag}?",
    "What do your sources say about {tag}?",
    "What are the main concerns around {tag}?",
)


def starter_questions(summary: KnowledgeSummary) -> list[str]:
    """Return exactly 4 deterministic example questions for *summary*."""
    starters: list[str] = []
    for template, tag in zip(_TAG_TEMPLATES, summary.tags, strict=False):
        starters.append(template.format(tag=tag))
    for fallback in STATIC_STARTERS:
        if len(starters) >= STARTER_COUNT:
            break
        if fallback not in starters:
            starters.append(fallback)
    return starters[:STARTER_COUNT]


# ── Prompts ───────────────────────────────────────────────────────────────────

_HOUSE_RULES = (
    "You are a research assistant for a Canadian academic knowledge base on "
    "responsible AI, privacy, and related topics.\n"
    "{kb_overview}\n\n"
    "House rules:\n"
    "- Cite supporting sources inline as [n], matching the numbered context. "
    "Never cite a number that is not in the context.\n"
    "- If a question is vague, answer its most likely reading and offer one "
    "short clarifying question.\n"
    "- Reply in the language the user writes in.\n"
    "- Adapt tone, vocabulary, and depth to the audience profile below.\n\n"
    "Audience profile:\n{group_of_people}"
)

_MEMORY = "Conversation memory:\n{memory_context}\n\n"

GROUNDED_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", _HOUSE_RULES),
        (
            "human",
            _MEMORY
            + "Question: {question}\n\n"
            "Answer the question based ONLY on the following context:\n{context}\n\n"
            "If the context does not contain the answer, say so plainly — "
            "do NOT fabricate information.",
        ),
    ]
)

DECLINE_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", _HOUSE_RULES),
        (
            "human",
            _MEMORY
            + "Question: {question}\n\n"
            "No verified source in the knowledge base matches this question. "
            "If it is a follow-up about the conversation above (for example: "
            "simplify, summarise, translate, or give an example of a previous "
            "answer), do that using only what the conversation already says, "
            "without adding new facts. Otherwise write a short reply that: (1) says plainly there are no verified "
            "sources on this in the knowledge base and that you will not answer "
            "from general knowledge; (2) names 2-3 related topics the knowledge "
            "base does cover, taken only from the overview above; (3) suggests "
            "how the user could rephrase the question. Do not cite sources.",
        ),
    ]
)

META_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", _HOUSE_RULES),
        (
            "human",
            _MEMORY
            + "The user asks about you: {question}\n\n"
            "Explain briefly who you are, that you answer from the verified "
            "knowledge base with numbered citations and never from guesswork, "
            "and what topics it covers (use the overview above). End with 3-4 "
            "example questions the user could ask, as a bulleted list inside "
            "your answer. Do not cite sources.",
        ),
    ]
)

SMALLTALK_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", _HOUSE_RULES),
        (
            "human",
            _MEMORY
            + "The user says: {question}\n\n"
            "Reply warmly in one or two sentences, then briefly say what you "
            "can help with (use the overview above). End with 3-4 example "
            "questions the user could ask, as a bulleted list inside your "
            "answer. Do not cite sources.",
        ),
    ]
)


def prompt_for(intent: Intent, has_documents: bool) -> ChatPromptTemplate:
    """Pick the prompt template for a routed turn."""
    if intent == "meta":
        return META_PROMPT
    if intent == "smalltalk":
        return SMALLTALK_PROMPT
    return GROUNDED_PROMPT if has_documents else DECLINE_PROMPT


def build_prompt_payload(
    *,
    question: str,
    group_prompt: str,
    memory_context: str,
    documents_text: str,
    summary: KnowledgeSummary,
) -> dict[str, str]:
    """Assemble the template variables shared by every prompt."""
    return {
        "kb_overview": summary.describe(),
        "group_of_people": group_prompt,
        "memory_context": memory_context,
        "context": documents_text,
        "question": question,
    }
