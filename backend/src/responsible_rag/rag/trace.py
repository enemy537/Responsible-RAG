"""Turn trace (spec §8.1): what one chat turn retrieved, used and flagged.

Stored as the ``trace`` map on the assistant message, so it shares the message's
TTL, erasure and archive. Admins read it in full on the Turn review page; ``RetrievedChunk``
order matches the answer's [n] citations.
"""

from dataclasses import asdict, dataclass, field


@dataclass
class RetrievedChunk:
    source_id: str
    title: str
    text: str
    dense_score: float
    rerank_score: float | None = None
    cited: bool = False


@dataclass
class TurnTrace:
    question: str
    intent: str = "question"
    search_query: str = ""
    retrieved: list[RetrievedChunk] = field(default_factory=list)
    #: Candidates below the relevance floor or the rerank minimum.
    dropped: int = 0
    models: dict = field(
        default_factory=lambda: {"router": "", "answer": "", "fallback_used": False}
    )
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: dict = field(default_factory=dict)  # per stage and "total"
    guardrails: dict = field(
        default_factory=lambda: {
            "declined": False,
            "citations_removed": False,
            "unverified": False,
            "truncated": False,
            "fallback_used": False,
            "output_replaced": False,
            "error_code": None,
        }
    )

    def to_dict(self) -> dict:
        return asdict(self)


#: Boolean guardrail flags, in display order.
FLAG_NAMES = (
    "declined",
    "citations_removed",
    "unverified",
    "truncated",
    "fallback_used",
    "output_replaced",
)


def active_flags(trace: dict) -> list[str]:
    """Names of the flags that are set (``error`` when an error code is present)."""
    guardrails = trace.get("guardrails") or {}
    flags = [name for name in FLAG_NAMES if guardrails.get(name)]
    if guardrails.get("error_code"):
        flags.append("error")
    return flags
