"""Mapping between stored conversation/message items and chat API payloads."""

from responsible_rag.api.schemas.chat import CitationSchema

DEFAULT_CONVERSATION_TITLE = "New conversation"


def conversation_to_response(
    doc: dict, messages: list[dict] | None = None, next_cursor: str | None = None
) -> dict:
    """Serialise a conversation (optionally with its first page of messages)."""
    return {
        "id": doc["conversation_id"],
        "title": doc.get("title", DEFAULT_CONVERSATION_TITLE),
        "profile_key": doc.get("profile_key"),
        "messages": [message_to_response(message) for message in (messages or [])],
        "message_count": doc.get("message_count", 0),
        "created_at": doc.get("created_at", ""),
        "updated_at": doc.get("updated_at", ""),
        "next_cursor": next_cursor,
    }


def conversation_to_list_item(doc: dict) -> dict:
    """Serialise a conversation document for the sidebar list."""
    return {
        "id": doc["conversation_id"],
        "title": doc.get("title", DEFAULT_CONVERSATION_TITLE),
        "last_message": doc.get("last_message"),
        "last_message_at": doc.get("last_message_at"),
        "created_at": doc.get("created_at", ""),
        "message_count": doc.get("message_count", 0),
    }


def message_to_response(doc: dict) -> dict:
    """Serialise a message document."""
    return {
        "id": doc["message_id"],
        "conversation_id": doc.get("conversation_id", ""),
        "role": doc.get("role", "user"),
        "content": doc.get("content", ""),
        "citations": doc.get("citations", []),
        "unverified": doc.get("unverified", False),
        "is_streaming": doc.get("is_streaming", False),
        "created_at": doc.get("created_at", ""),
    }


def build_citations(sources: list[dict], cited: frozenset[int] | set[int]) -> list[CitationSchema]:
    """Citations for the chunks the answer actually cites, keeping their [n] numbers."""
    return [
        CitationSchema(
            id=f"cit-{source['number']}",
            source_id=source.get("source_id", ""),
            source_title=source.get("source_title", "Unknown source"),
            source_type=source.get("source_type", "pdf"),
            authors=source.get("authors") or [],
            publication_date=source.get("publication_date") or None,
            publisher=source.get("publisher") or None,
            url=source.get("url") or "",
            doi=source.get("doi") or "",
            language=source.get("language") or None,
            description=source.get("description") or None,
            tags=source.get("tags") or [],
            content_sensitivity=source.get("content_sensitivity") or "low",
            excerpt=source.get("excerpt", ""),
            number=source["number"],
        )
        for source in sources
        if source["number"] in cited
    ]
