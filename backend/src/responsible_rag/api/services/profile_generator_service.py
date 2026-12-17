"""
services/profile_generator_service.py — Personalised profile prompt generation
================================================================================
Wraps :class:`responsible_rag.rag.profiles.ProfileAugmenter` as a lazy singleton for the
API layer, using the configured embedder and vector store.

Low-memory strategy:
    - ``ProfileAugmenter`` (and its underlying vector-store retriever) are
      initialised once on first use and cached for the lifetime of the process.
    - The embedder and vector store are shared via ``adapters.factory``.
"""

import logging

from responsible_rag.adapters.factory import get_embedder, get_vector_store
from responsible_rag.rag.profiles import ProfileAugmenter

logger = logging.getLogger(__name__)


class ProfileGeneratorService:
    """
    Generates personalised system prompts from demographic profiles.

    Wraps :class:`ProfileAugmenter` with lazy initialisation so that the
    embedding model and profiles vector store are only loaded on demand.
    """

    def __init__(self):
        self._augmenter: ProfileAugmenter | None = None

    # ── Lazy init ─────────────────────────────────────────────────────────────

    def _get_augmenter(self) -> ProfileAugmenter:
        if self._augmenter is None:
            self._augmenter = ProfileAugmenter(get_embedder(), get_vector_store())
            logger.info("ProfileAugmenter initialised")
        return self._augmenter

    # ── Prompt generation ─────────────────────────────────────────────────────

    @property
    def last_source_titles(self) -> list[str]:
        """Source titles used in the most recent generation (delegates to augmenter)."""
        return self._get_augmenter().last_source_titles

    @property
    def last_search_failed(self) -> bool:
        """Whether the most recent generation missed evidence because a search failed."""
        return self._get_augmenter().last_search_failed

    def generate_prompt(
        self,
        *,
        user_profile: dict[str, str] | None = None,
        user_query: str = "",
        retrieved_documents: str = "",
    ) -> str:
        """
        Build a personalised system prompt using the profiles knowledge base.

        Parameters
        ----------
        user_profile:
            Demographic data (keys match ``STANDARD_PROFILE`` in
            ``responsible_rag.rag.profiles``).  Missing keys fall back to defaults.
        user_query:
            The user's question.
        retrieved_documents:
            Pre-formatted context from the main RAG retriever (optional).

        Returns
        -------
        str
            Fully rendered ``DYNAMIC_PROFILE_TEMPLATE`` prompt string.
        """
        augmenter = self._get_augmenter()
        return augmenter.build_prompt(
            user_profile=user_profile,
            user_query=user_query,
            retrieved_documents=retrieved_documents,
        )
