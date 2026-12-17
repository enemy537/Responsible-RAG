"""rag_chain.py — End-to-end RAG chain.

:class:`RAGChain` first routes the message (see :mod:`responsible_rag.rag.router`).
Capability questions and greetings are answered without retrieval. Real
questions retrieve **once**, are re-ranked by a cross-encoder
(see :mod:`responsible_rag.rag.retrieval`), then are answered from the retrieved context
(grounded, with citations), or — when nothing relevant was found — with a
decline-and-redirect reply that never uses the model's own knowledge.

Usage
-----
    from responsible_rag.config import get_settings
    from responsible_rag.rag.chain import RAGChain

    chain  = RAGChain(get_settings())
    result = chain.invoke("What is predictive policing?", group_prompt)
    print(result.answer, result.sources)
"""

import logging
import re
import time
from dataclasses import dataclass, field

from responsible_rag.adapters.factory import get_embedder, get_llm, get_reranker, get_vector_store
from responsible_rag.adapters.llm import LLMError, LLMTruncated, begin_call_log
from responsible_rag.adapters.ports import LLM
from responsible_rag.config import Settings
from responsible_rag.rag.guardrails import (
    SAFE_FALLBACK,
    check_output,
    decline_text,
    strip_control_tokens,
    validate_citations,
)
from responsible_rag.rag.prompts import answer_messages
from responsible_rag.rag.retrieval import Retriever, ScoredDocument
from responsible_rag.rag.router import (
    Intent,
    KnowledgeSummary,
    KnowledgeSummaryProvider,
    get_summary_provider,
    route_message,
)
from responsible_rag.rag.trace import RetrievedChunk, TurnTrace

logger = logging.getLogger(__name__)


@dataclass
class RAGResult:
    """Return type for RAG chain invocation."""

    answer: str
    sources: list[dict]
    intent: str = "question"
    #: Query the retriever searched with (the question, or the router's rewrite).
    search_query: str = ""
    #: A grounded answer that cites no retrieved source (logged for review).
    unverified: bool = False
    #: Guardrail flags raised while answering (merged into the trace).
    guardrails: dict = field(default_factory=dict)
    #: 1-based numbers of the retrieved chunks the answer cites.
    cited: frozenset[int] = frozenset()
    #: What the turn did, for the admin Turn review page (set by ``invoke``).
    trace: TurnTrace | None = None


def _get_source_label(doc) -> str:
    """Extract a human-readable source label from a document's metadata."""
    for key in ("source_title", "title", "source"):
        value = doc.metadata.get(key)
        if value:
            return str(value)
    return "Unknown source"


def _format_docs(docs) -> str:
    """Format docs with source references for the LLM context."""
    return "\n\n".join(
        f"[{i + 1}]: {_get_source_label(doc)}\n{doc.page_content}" for i, doc in enumerate(docs)
    )


_EXCERPT_NOISE = re.compile(r"<br\s*/?>|\||-{3,}\s*end of page\.?\s*page_number=\d+\s*-{0,}|[*_#`]{1,3}")


def _clean_excerpt(text: str, limit: int = 300) -> str:
    """Flatten table pipes, <br> tags and runs of whitespace into readable prose."""
    return " ".join(_EXCERPT_NOISE.sub(" ", text or "").split())[:limit]


def _extract_source_metadata(docs) -> list[dict]:
    """One entry per retrieved chunk, numbered as the prompt numbers them.

    ``[n]`` in an answer refers to the nth retrieved chunk, so entries are
    never deduplicated: two chunks of one paper keep two numbers.
    """
    sources: list[dict] = []
    for number, doc in enumerate(docs, start=1):
        meta = doc.metadata
        sources.append(
            {
                "number": number,
                "source_id": meta.get("source_id") or _get_source_label(doc),
                "source_title": meta.get("source_title", _get_source_label(doc)),
                "source_type": meta.get("source_type", "pdf"),
                "authors": meta.get("authors", []),
                "publication_date": meta.get("publication_date") or None,
                "publisher": meta.get("publisher") or None,
                "url": meta.get("url", ""),
                "doi": meta.get("doi", ""),
                "language": meta.get("language") or None,
                "description": meta.get("description") or None,
                "tags": meta.get("tags", []),
                "content_sensitivity": meta.get("content_sensitivity", "low"),
                "excerpt": _clean_excerpt(doc.page_content),
            }
        )
    return sources


class RAGChain:
    """Retrieval-Augmented Generation chain."""

    def __init__(
        self,
        settings: Settings,
        summary_provider: KnowledgeSummaryProvider | None = None,
        llm: LLM | None = None,
    ) -> None:
        logger.info("Initialising RAGChain (model=%s).", settings.llm.answer_model)

        self._settings = settings
        self._retriever = Retriever(get_embedder(), get_vector_store(), get_reranker(), settings)

        self._llm = llm or get_llm()
        self._summary_provider = summary_provider or get_summary_provider()
        logger.info("RAGChain ready.")

    def _knowledge_summary(self) -> KnowledgeSummary:
        """Current knowledge summary, or a generic one when unavailable."""
        provider = getattr(self, "_summary_provider", None)
        return provider.get() if provider is not None else KnowledgeSummary()

    def invoke(self, question: str, group_prompt: str, memory_context: str = "") -> RAGResult:
        """Run the RAG pipeline and return the answer with its sources."""
        calls = begin_call_log()
        started = time.perf_counter()
        route = route_message(question, memory_context, self._llm)
        routed = time.perf_counter()
        scored, dropped = (
            self._retrieve(route.search_query) if route.intent == "question" else ([], 0)
        )
        retrieved = time.perf_counter()
        documents = [item.document for item in scored]
        if route.search_query != question:
            logger.info("Searching with rewritten query: %r", route.search_query)
        result = self.answer(question, group_prompt, memory_context, documents, route.intent)
        result.search_query = route.search_query
        done = time.perf_counter()
        result.trace = self._build_trace(
            question,
            route,
            scored,
            dropped,
            result,
            calls,
            {
                "route": _ms(routed - started),
                "retrieve": _ms(retrieved - routed),
                "answer": _ms(done - retrieved),
                "total": _ms(done - started),
            },
        )
        return result

    def _retrieve(self, query: str) -> tuple[list[ScoredDocument], int]:
        """Dense search, then rerank (degrades to first-stage order on failure)."""
        return self._retriever.retrieve_with_stats(query)

    def _build_trace(self, question, route, scored, dropped, result, calls, latency) -> TurnTrace:
        llm = self._settings.llm
        by_role = {call["role"]: call for call in calls}
        guardrails = {
            "declined": False,
            "citations_removed": False,
            "unverified": False,
            "truncated": False,
            "output_replaced": False,
            "error_code": None,
            **result.guardrails,
            "fallback_used": any(call["fallback_used"] for call in calls),
        }
        return TurnTrace(
            question=strip_control_tokens(question),
            intent=route.intent,
            search_query=route.search_query,
            retrieved=[
                RetrievedChunk(
                    source_id=str(item.document.metadata.get("source_id", "")),
                    title=_get_source_label(item.document),
                    text=item.document.page_content,
                    dense_score=round(item.dense_score, 4),
                    rerank_score=round(item.score, 4) if item.reranked else None,
                    cited=(index + 1) in result.cited,
                )
                for index, item in enumerate(scored)
            ],
            dropped=dropped,
            models={
                "router": by_role.get("router", {}).get("model", llm.router_model),
                "answer": by_role.get("answer", {}).get("model", llm.answer_model),
                "fallback_used": guardrails["fallback_used"],
            },
            tokens_in=sum(call["tokens_in"] for call in calls),
            tokens_out=sum(call["tokens_out"] for call in calls),
            latency_ms=latency,
            guardrails=guardrails,
        )

    def answer(
        self,
        question: str,
        group_prompt: str,
        memory_context: str,
        documents: list,
        intent: Intent = "question",
        summary: KnowledgeSummary | None = None,
    ) -> RAGResult:
        """Answer according to *intent* and *documents*.

        Meta and smalltalk intents ignore documents. A question with documents
        is grounded; without, it gets the fixed decline reply (no LLM call). Split out
        from :meth:`invoke` so each behaviour is testable without a vector
        store or an LLM.
        """
        if intent != "question":
            documents = []
        summary = summary or self._knowledge_summary()

        if intent == "question" and not documents:
            # Nothing verified to ground an answer: decline without calling the model.
            logger.info("No relevant documents for this question — declining.")
            return RAGResult(
                answer=decline_text(summary.tags),
                sources=[],
                intent=intent,
                guardrails={"declined": True},
            )

        messages = answer_messages(
            intent,
            question=question,
            group_prompt=group_prompt,
            memory_context=memory_context,
            documents_text=_format_docs(documents) if documents else "",
            summary=summary,
        )
        flags: dict = {}
        try:
            text = self._llm.complete(messages, role="answer")
        except LLMTruncated:
            logger.warning("Answer truncated at max_tokens; using the safe fallback.")
            text = SAFE_FALLBACK
            flags["truncated"] = True
        except LLMError as exc:
            logger.warning("Answer model unavailable (%s); using the safe fallback.", exc)
            text = SAFE_FALLBACK
            flags["llm_unavailable"] = True
        text, problem = check_output(text, max_chars=self._settings.llm.max_output_chars)
        if problem:
            logger.warning("Unusable LLM output (%s); using the safe fallback.", problem)
            flags.update(output_replaced=True, error_code=problem)
            return RAGResult(answer=text, sources=[], intent=intent, guardrails=flags)

        unverified = False
        cited: frozenset[int] = frozenset()
        if intent == "question":
            report = validate_citations(text, len(documents))
            text, unverified, cited = report.text, report.unverified, frozenset(report.cited)
            flags.update(citations_removed=bool(report.removed), unverified=unverified)
            if unverified:
                logger.warning("Unverified answer: no valid citations for %r", question[:80])

        return RAGResult(
            answer=text,
            sources=_extract_source_metadata(documents),
            intent=intent,
            unverified=unverified,
            guardrails=flags,
            cited=cited,
        )


def _ms(seconds: float) -> int:
    return round(seconds * 1000)
