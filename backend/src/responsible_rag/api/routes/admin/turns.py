"""Admin Turn review (spec §8.1): traces of chat turns, consent-gated server-side."""

from fastapi import APIRouter, Depends, Query

from responsible_rag.api.deps import get_turn_review_service
from responsible_rag.api.security import require_admin
from responsible_rag.api.services.turn_review_service import TurnReviewService

router = APIRouter()


@router.get("")
async def list_turns(
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None, description="next_cursor from the previous page"),
    date_from: str | None = Query(None, description="ISO date or datetime, inclusive"),
    date_to: str | None = Query(None, description="ISO date or datetime, inclusive"),
    flag: str | None = Query(None, description="e.g. declined, unverified, fallback_used"),
    source_id: str | None = None,
    model: str | None = None,
    user_id: str | None = None,
    service: TurnReviewService = Depends(get_turn_review_service),
    admin: dict = Depends(require_admin),
):
    """Turns newest first, with question and answer (admins always see full content)."""
    return service.list_turns(
        limit=limit,
        cursor=cursor,
        date_from=date_from,
        date_to=date_to,
        flag=flag,
        source_id=source_id,
        model=model,
        user_id=user_id,
    )


@router.get("/summary")
async def summarize_turns(
    date_from: str | None = Query(None, description="ISO date or datetime, inclusive"),
    date_to: str | None = Query(None, description="ISO date or datetime, inclusive"),
    service: TurnReviewService = Depends(get_turn_review_service),
    admin: dict = Depends(require_admin),
):
    """Exact turn counts for the dashboard: total, flagged and per guardrail flag."""
    return service.summarize(date_from=date_from, date_to=date_to)


@router.get("/{message_id}")
async def get_turn(
    message_id: str,
    service: TurnReviewService = Depends(get_turn_review_service),
    admin: dict = Depends(require_admin),
):
    """One turn: question, retrieved chunks with scores, answer, guardrail flags."""
    return service.get_turn(message_id)
