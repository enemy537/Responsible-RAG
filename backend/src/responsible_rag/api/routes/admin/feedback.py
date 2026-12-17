"""Admin feedback list (ratings and general feedback), newest first."""

from fastapi import APIRouter, Depends, Query

from responsible_rag.api.deps import get_feedback_repository
from responsible_rag.api.security import require_admin
from responsible_rag.data.feedback import FeedbackRepository

router = APIRouter()


@router.get("")
async def list_feedback(
    limit: int = Query(50, ge=1, le=200),
    cursor: str | None = Query(None, description="next_cursor from the previous page"),
    feedback: FeedbackRepository = Depends(get_feedback_repository),
    admin: dict = Depends(require_admin),
):
    """One page of feedback. ``user_id`` is a UUID (null when submitted anonymously)."""
    items, next_cursor = feedback.list_recent(limit, cursor)
    return {"feedback": items, "next_cursor": next_cursor, "limit": limit}
