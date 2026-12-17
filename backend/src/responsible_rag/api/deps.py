"""FastAPI dependency providers.

Heavy resources (RAG chain, profile generator, memory agent) are lazy
singletons; repositories are cheap wrappers over the shared boto3 DynamoDB
resource, so route handlers never touch the driver directly.
"""

from functools import lru_cache

from fastapi import Depends

from responsible_rag.api.security import get_current_user
from responsible_rag.config import get_settings
from responsible_rag.data import schema
from responsible_rag.data.alerts import AlertRepository
from responsible_rag.data.client import get_table
from responsible_rag.data.conversations import ConversationRepository, MessageRepository
from responsible_rag.data.feedback import FeedbackRepository
from responsible_rag.data.sources import SourceRepository
from responsible_rag.data.turns import TurnRepository
from responsible_rag.data.users import ConsentRepository, ProfileRepository, UserRepository

__all__ = [
    "get_settings",
    "get_alert_repository",
    "get_consent_repository",
    "get_conversation_repository",
    "get_feedback_repository",
    "get_message_repository",
    "get_optional_alert_repository",
    "get_profile_repository",
    "get_source_repository",
    "get_user_repository",
    "get_rag_chain",
    "get_summary_provider",
    "get_profile_generator",
    "get_memory_agent",
    "get_source_service",
    "get_chat_service",
    "get_user_service",
    "get_turn_review_service",
]


# ── Repositories (DynamoDB tables; see ``data/schema.py``) ────────────────────


def get_user_repository() -> UserRepository:
    return UserRepository(get_table(schema.USERS))


def get_profile_repository() -> ProfileRepository:
    return ProfileRepository(get_table(schema.USERS))


def get_consent_repository() -> ConsentRepository:
    return ConsentRepository(get_table(schema.USERS))


def get_conversation_repository() -> ConversationRepository:
    return ConversationRepository(get_table(schema.CONVERSATIONS))


def get_message_repository() -> MessageRepository:
    return MessageRepository(get_table(schema.MESSAGES))


def get_feedback_repository() -> FeedbackRepository:
    return FeedbackRepository(get_table(schema.FEEDBACK))


def get_source_repository() -> SourceRepository:
    return SourceRepository(get_table(schema.SOURCES))


def get_alert_repository() -> AlertRepository:
    return AlertRepository(get_table(schema.ALERTS))


def get_optional_alert_repository() -> AlertRepository:
    """Alerts repository for the dashboard (which tolerates read failures itself)."""
    return get_alert_repository()


def get_turn_repository() -> TurnRepository:
    return TurnRepository(get_table(schema.MESSAGES))


def get_turn_review_service(
    turns: TurnRepository = Depends(get_turn_repository),
    users: UserRepository = Depends(get_user_repository),
):
    """Provide the admin turn-review service (consent gate lives inside it)."""
    from responsible_rag.api.services.turn_review_service import TurnReviewService

    return TurnReviewService(turns=turns, users=users)


# ── Lazy singletons ───────────────────────────────────────────────────────────


@lru_cache(maxsize=1)
def _build_rag_chain():
    from responsible_rag.rag.chain import RAGChain

    return RAGChain(get_settings())


def get_rag_chain():
    """Provide the cached RAG chain, built on first use."""
    return _build_rag_chain()


def get_summary_provider():
    """Provide the shared cached knowledge-summary provider."""
    from responsible_rag.rag.router import get_summary_provider as _provider

    return _provider()


@lru_cache(maxsize=1)
def _build_profile_generator():
    from responsible_rag.api.services.profile_generator_service import ProfileGeneratorService

    return ProfileGeneratorService()


def get_profile_generator():
    """Provide the cached profile-generator service, built on first use."""
    return _build_profile_generator()


@lru_cache(maxsize=1)
def get_memory_agent():
    """Provide the cached conversation-memory agent."""
    from responsible_rag.rag.memory import MemoryAgent

    return MemoryAgent()


def get_source_service():
    """Provide a source service bound to the shared knowledge base."""
    from responsible_rag.api.services.source_service import SourceService

    return SourceService(catalog=get_source_repository(), alerts=get_alert_repository())


def get_chat_service(
    conversations: ConversationRepository = Depends(get_conversation_repository),
    messages: MessageRepository = Depends(get_message_repository),
    profiles: ProfileRepository = Depends(get_profile_repository),
    feedback: FeedbackRepository = Depends(get_feedback_repository),
    consent: ConsentRepository = Depends(get_consent_repository),
    current_user: dict = Depends(get_current_user),
):
    """Provide the chat service.

    A user who declined chat-history storage still gets working conversations,
    but every item is written with a ``ttl`` so DynamoDB deletes it an hour later.
    """
    from responsible_rag.api.services.chat_service import ChatService

    settings = get_settings()
    keeps_history = consent.has_chat_history_consent(
        current_user.get("sub", ""),
        default=settings.chat_history_default_consent,
    )

    return ChatService(
        conversations=conversations,
        messages=messages,
        profiles=profiles,
        feedback=feedback,
        ephemeral_ttl_seconds=None if keeps_history else settings.ephemeral_history_ttl_seconds,
        memory_agent=get_memory_agent(),
        memory_window_tokens=settings.memory_window_tokens,
        history_limit=settings.memory_history_fetch_limit,
    )


def get_user_service(
    users: UserRepository = Depends(get_user_repository),
    profiles: ProfileRepository = Depends(get_profile_repository),
    consent: ConsentRepository = Depends(get_consent_repository),
    conversations: ConversationRepository = Depends(get_conversation_repository),
    messages: MessageRepository = Depends(get_message_repository),
    feedback: FeedbackRepository = Depends(get_feedback_repository),
):
    """Provide the admin user service wired to the request-scoped repositories."""
    from responsible_rag.api.services.user_service import UserService

    return UserService(
        users=users,
        profiles=profiles,
        consent=consent,
        conversations=conversations,
        messages=messages,
        feedback=feedback,
    )
