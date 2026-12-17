"""
routes/feedback.py — Feedback endpoints
=========================================
Endpoints:
    POST /api/v1/feedback/message  — Rate a specific message (thumbs up/down)
    POST /api/v1/feedback          — Submit general feedback
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends

from responsible_rag.api.deps import get_feedback_repository
from responsible_rag.api.schemas.feedback import (
    FeedbackResponse,
    FeedbackSubmitRequest,
    MessageFeedbackRequest,
)
from responsible_rag.api.security import get_optional_user
from responsible_rag.data.feedback import FeedbackRepository

router = APIRouter()


@router.post("/message", response_model=FeedbackResponse)
async def submit_message_feedback(
    body: MessageFeedbackRequest,
    feedback: FeedbackRepository = Depends(get_feedback_repository),
    current_user: dict | None = Depends(get_optional_user),
):
    """
    Record thumbs up / thumbs down feedback on a specific chat message.

    Works for both authenticated and anonymous users (no token needed).
    """
    doc = {
        "user_id": current_user.get("sub") if current_user else None,
        "conversation_id": body.conversation_id,
        "message_id": body.message_id,
        "rating": body.rating,
        "comment": body.comment,
        "feedback_type": f"thumbs_{body.rating}",
        "created_at": datetime.now(UTC).isoformat(),
    }
    return FeedbackResponse(id=feedback.add(doc), status="recorded")


@router.post("", response_model=FeedbackResponse)
async def submit_general_feedback(
    body: FeedbackSubmitRequest,
    feedback: FeedbackRepository = Depends(get_feedback_repository),
    current_user: dict | None = Depends(get_optional_user),
):
    """
    Submit general feedback from the feedback page.

    Not tied to any specific conversation or message.
    """
    doc = {
        "user_id": current_user.get("sub") if current_user else None,
        "feedback_type": body.feedback_type,
        "subject": body.subject,
        "message": body.message,
        "include_anonymous_data": body.include_anonymous_data,
        "created_at": datetime.now(UTC).isoformat(),
    }
    return FeedbackResponse(id=feedback.add(doc), status="recorded")
