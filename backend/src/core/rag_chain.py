"""rag_chain.py — End-to-end RAG chain.

:class:`RAGChain` first routes the message (see :mod:`src.core.chat_guide`).
Capability questions and greetings are answered without retrieval. Real
questions retrieve **once**, are optionally re-ranked by a cross-encoder
(see :mod:`src.core.reranker`), then are answered from the retrieved context
(grounded, with citations), or — when nothing relevant was found — with a
decline-and-redirect reply that never uses the model's own knowledge.

Usage
-----
    from src.core.config import get_settings
    from src.core.rag_chain import RAGChain

    chain  = RAGChain(get_settings())
    result = chain.invoke("What is predictive policing?", group_prompt)
    print(result.answer, result.sources)
"""

import logging
from dataclasses import dataclass

from langchain.chat_models import init_chat_model
from langchain_core.output_parsers import StrOutputParser
from langsmith import traceable

from src.core.chat_guide import (
    Intent,
    KnowledgeSummary,
    KnowledgeSummaryProvider,
    build_prompt_payload,
    get_summary_provider,
    prompt_for,
    route_message,
)
from src.core.config import Settings
from src.core.reranker import create_reranker
from src.core.retrievers import RelevanceRetriever
from src.core.vector_store import get_shared_knowledge_base

logger = logging.getLogger(__name__)


@dataclass
class RAGResult:
    """Return type for RAG chain invocation."""

    answer: str
    sources: list[dict]
    intent: str = "question"
    #: Query the retriever searched with (the question, or the router's rewrite).
    search_query: str = ""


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
        f"[{i + 1}]: {_get_source_label(doc)}\n{doc.page_content}"
        for i, doc in enumerate(docs)
    )


def _extract_source_metadata(docs) -> list[dict]:
    """Extract unique source metadata from retrieved documents.

    Returns one entry per unique source (deduplicated by ``source_id``).
    All metadata fields were stored during ingestion from the MongoDB
    Source record, so no additional database lookup is needed.
    """
    seen = set()
    sources: list[dict] = []
    for doc in docs:
        meta = doc.metadata
        sid = meta.get("source_id") or _get_source_label(doc)
        if sid in seen:
            continue
        seen.add(sid)
        sources.append(
            {
                "source_id": sid,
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
                "excerpt": doc.page_content[:300],
            }
        )
    return sources


class RAGChain:
    """Retrieval-Augmented Generation chain."""

    def __init__(
        self,
        settings: Settings,
        summary_provider: KnowledgeSummaryProvider | None = None,
    ) -> None:
        logger.info("Initialising RAGChain (model=%s).", settings.llm_model)

        self._settings = settings
        self._retriever = RelevanceRetriever(get_shared_knowledge_base(), settings)
        self._reranker = create_reranker(settings)

        self._llm = init_chat_model(
            model=settings.llm_model,
            temperature=settings.llm_temperature,
        )
        # Temperature 0 keeps the per-turn routing call deterministic.
        self._router_llm = init_chat_model(model=settings.llm_model, temperature=0)
        self._summary_provider = summary_provider or get_summary_provider()
        logger.info("RAGChain ready.")

    def _knowledge_summary(self) -> KnowledgeSummary:
        """Current knowledge summary, or a generic one when unavailable."""
        provider = getattr(self, "_summary_provider", None)
        return provider.get() if provider is not None else KnowledgeSummary()

    @traceable(name="rag_chain_invoke", run_type="chain")
    def invoke(
        self, question: str, group_prompt: str, memory_context: str = ""
    ) -> RAGResult:
        """Run the RAG pipeline and return the answer with its sources."""
        router = getattr(self, "_router_llm", None) or self._llm
        route = route_message(question, memory_context, router)
        documents = (
            self._retrieve(route.search_query) if route.intent == "question" else []
        )
        if route.search_query != question:
            logger.info("Searching with rewritten query: %r", route.search_query)
        result = self.answer(question, group_prompt, memory_context, documents, route.intent)
        result.search_query = route.search_query
        return result

    def _retrieve(self, query: str) -> list:
        """Retrieve relevant documents, then keep those the reranker confirms."""
        documents = self._retriever.retrieve(query)
        reranker = getattr(self, "_reranker", None)
        if reranker is None or not documents:
            return documents
        try:
            return list(reranker.compress_documents(documents, query))
        except Exception:
            # Degrade, don't fail the chat: first-stage results already
            # passed the relevance floor, so they are a valid answer basis.
            logger.warning(
                "Re-ranking failed; using %d first-stage documents.",
                len(documents),
                exc_info=True,
            )
            return documents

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
        is grounded; without, it gets the decline-and-redirect reply. Split out
        from :meth:`invoke` so each behaviour is testable without a vector
        store or an LLM.
        """
        if intent != "question":
            documents = []
        payload = build_prompt_payload(
            question=question,
            group_prompt=group_prompt,
            memory_context=memory_context,
            documents_text=_format_docs(documents) if documents else "",
            summary=summary or self._knowledge_summary(),
        )

        prompt = prompt_for(intent, bool(documents))
        text = (prompt | self._llm | StrOutputParser()).invoke(payload)

        if intent == "question" and not documents:
            logger.info("No relevant documents for this question — declining.")

        return RAGResult(
            answer=text, sources=_extract_source_metadata(documents), intent=intent
        )
