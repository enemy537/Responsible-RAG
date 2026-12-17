"""Guardrails against LLM failure (spec §8). Pure functions: no I/O, no model calls."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ValidationError, field_validator

logger = logging.getLogger(__name__)

# ── User-facing fixed texts ──────────────────────────────────────────────────

DECLINE_TEMPLATE = (
    "I could not find verified sources on this in the knowledge base, so I will "
    "not answer from general knowledge.{topics} You could try rephrasing the "
    "question, or asking about one of these topics."
)
SAFE_FALLBACK = (
    "Sorry, I could not produce a reliable answer just now. Please try again, "
    "or rephrase your question."
)

# ── Prompt injection: control tokens and delimited context ───────────────────

#: gpt-oss / harmony control tokens such as ``<|start|>`` or ``<|channel|>``.
_CONTROL_TOKEN = re.compile(r"<\|[^|>\n]{0,40}\|>")
#: Closing/opening delimiters that would let text escape our ``<context>`` block.
_DELIMITER = re.compile(r"</?\s*(?:context|profile|memory)\s*>", re.IGNORECASE)


def strip_control_tokens(text: str) -> str:
    """Remove harmony control tokens and our own delimiters from untrusted text."""
    return _DELIMITER.sub("", _CONTROL_TOKEN.sub("", text or ""))


def delimit_context(text: str, label: str = "context") -> str:
    """Wrap untrusted text (chunks, memory, profile) in a data-only block."""
    return f"<{label}>\n{strip_control_tokens(text)}\n</{label}>"


# ── Structured output: the router ────────────────────────────────────────────

MAX_SEARCH_QUERY_CHARS = 300
_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


class RouterDecision(BaseModel):
    intent: Literal["meta", "smalltalk", "question"]
    search_query: str = ""

    @field_validator("intent", mode="before")
    @classmethod
    def _normalise(cls, value: object) -> str:
        return str(value).strip().lower()

    @field_validator("search_query", mode="before")
    @classmethod
    def _query(cls, value: object) -> str:
        return str(value or "").strip()


def parse_router_decision(raw: str) -> RouterDecision | None:
    """Validate the router's JSON reply; ``None`` means it was unusable."""
    match = _JSON_OBJECT.search(raw or "")
    if not match:
        return None
    try:
        return RouterDecision.model_validate_json(match.group(0))
    except ValidationError:
        return None


# ── Grounding: citations ─────────────────────────────────────────────────────

_CITATION = re.compile(r"\[(\d+)\]")


@dataclass
class CitationReport:
    text: str
    removed: list[int] = field(default_factory=list)
    cited: set[int] = field(default_factory=set)

    @property
    def unverified(self) -> bool:
        """True when the answer cites no retrieved source at all."""
        return not self.cited


def validate_citations(answer: str, num_sources: int) -> CitationReport:
    """Drop ``[n]`` markers that do not match a retrieved chunk (1..num_sources)."""
    removed: list[int] = []
    cited: set[int] = set()

    def keep(match: re.Match[str]) -> str:
        n = int(match.group(1))
        if 1 <= n <= num_sources:
            cited.add(n)
            return match.group(0)
        removed.append(n)
        return ""

    text = _CITATION.sub(keep, answer)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", re.sub(r"[ \t]{2,}", " ", text))
    if removed:
        logger.warning("Removed invalid citations %s", removed)
    return CitationReport(text=text.strip(), removed=removed, cited=cited)


# ── Output checks ────────────────────────────────────────────────────────────

# gpt-oss "analysis" channel leaking into the reply.
_LEAK = re.compile(
    r"<\|(?:channel|start|message|end|return|call)\|>|assistantfinal|^\s*analysis\b[:\s]",
    re.IGNORECASE,
)


def has_reasoning_leak(text: str) -> bool:
    return bool(_LEAK.search(text))


def check_output(text: str, *, max_chars: int = 8000) -> tuple[str, str | None]:
    """Return ``(text, problem)``; a problem replaces the text with the safe fallback.

    Problems: ``empty`` and ``reasoning_leak``. Over-long replies are cut at a
    sentence boundary (not a failure). Truncation at ``max_tokens`` is reported by the
    LLM adapter as ``LLMTruncated`` and handled by the caller.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return SAFE_FALLBACK, "empty"
    if has_reasoning_leak(cleaned):
        return SAFE_FALLBACK, "reasoning_leak"
    if len(cleaned) > max_chars:
        cut = cleaned[:max_chars]
        end = max(cut.rfind(". "), cut.rfind("\n"))
        cleaned = cut[: end + 1] if end > max_chars // 2 else cut
    return cleaned, None


def decline_text(topics: list[str]) -> str:
    """The deterministic reply when nothing relevant was retrieved (no LLM call)."""
    listed = f" The knowledge base covers topics such as {', '.join(topics[:3])}." if topics else ""
    return DECLINE_TEMPLATE.format(topics=listed)
