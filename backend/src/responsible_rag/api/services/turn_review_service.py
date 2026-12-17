"""Admin Turn review: list and open turn traces.

Admins always see the full turn (question, search query, retrieved text, answer)
for quality review. ``research_data_consent`` is reported for context only: the
consent gate applies where data leaves the app (``data/research_export.py``) and
to the user's demographic profile, which a turn's detail includes only with consent.
"""

import base64
import json

from responsible_rag.api.errors import NotFoundError, ValidationError
from responsible_rag.data.turns import TurnRepository
from responsible_rag.data.users import UserRepository
from responsible_rag.rag.trace import active_flags

#: Demographic profile fields shown on a turn when the user gave research consent.
PROFILE_FIELDS = (
    "profile_mode",
    "age_range",
    "gender_identity",
    "pronouns",
    "primary_language",
    "disability",
    "immigration_status",
    "indigenous_identity",
    "education_level",
    "literacy_comfort_ai",
)


def _encode(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": offset}).encode()).decode()


def _decode(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return max(0, int(json.loads(base64.urlsafe_b64decode(cursor.encode()))["o"]))
    except (ValueError, KeyError, TypeError):
        raise ValidationError("Invalid cursor") from None


def _upper_bound(value: str) -> str:
    """Make a bare date inclusive: '2026-12-01' also matches times on that day."""
    return value if "T" in value else value + "~"


class TurnReviewService:
    def __init__(self, *, turns: TurnRepository, users: UserRepository) -> None:
        self._turns = turns
        self._users = users

    # ── Public API ────────────────────────────────────────────────────────────

    def list_turns(
        self,
        *,
        limit: int = 20,
        cursor: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        flag: str | None = None,
        source_id: str | None = None,
        model: str | None = None,
        user_id: str | None = None,
    ) -> dict:
        consent = self._consent_by_user()
        matched = [
            item
            for item in self._turns.scan_traced()
            if self._matches(item, date_from, date_to, flag, source_id, model, user_id)
        ]
        start = _decode(cursor)
        page = matched[start : start + limit]
        more = start + limit < len(matched)
        return {
            "turns": [self._summary(item, consent) for item in page],
            "next_cursor": _encode(start + limit) if more else None,
            "limit": limit,
        }

    def summarize(self, *, date_from: str | None = None, date_to: str | None = None) -> dict:
        """Exact counts over every turn in the range: total, flagged and per flag."""
        by_flag: dict[str, int] = {}
        total = flagged = 0
        for item in self._turns.scan_traced():
            if not self._matches(item, date_from, date_to, None, None, None, None):
                continue
            total += 1
            flags = active_flags(item["trace"])
            flagged += bool(flags)
            for name in flags:
                by_flag[name] = by_flag.get(name, 0) + 1
        return {"total": total, "flagged": flagged, "by_flag": by_flag}

    def get_turn(self, message_id: str) -> dict:
        item = self._turns.get_traced(message_id)
        if item is None:
            raise NotFoundError("Turn not found")
        consent = self._consent_by_user()
        return self._detail(item, consent)

    # ── Internals ─────────────────────────────────────────────────────────────

    def _consent_by_user(self) -> dict[str, bool]:
        return {
            user["user_id"]: bool((user.get("consent") or {}).get("research_data_consent", False))
            for user in self._users.summaries()
        }

    @staticmethod
    def _matches(item, date_from, date_to, flag, source_id, model, user_id) -> bool:
        trace = item["trace"]
        created = item.get("created_at", "")
        if date_from and created < date_from:
            return False
        if date_to and created > _upper_bound(date_to):
            return False
        if user_id and item.get("user_id") != user_id:
            return False
        if flag and flag not in active_flags(trace):
            return False
        if source_id and not any(c.get("source_id") == source_id for c in trace.get("retrieved", [])):
            return False
        if model:
            models = trace.get("models") or {}
            if model not in (models.get("router"), models.get("answer")):
                return False
        return True

    def _summary(self, item: dict, consent: dict[str, bool]) -> dict:
        trace = item["trace"]
        owner = item.get("user_id", "")
        retrieved = trace.get("retrieved", [])
        summary = {
            "message_id": item["message_id"],
            "conversation_id": item.get("conversation_id", ""),
            "user_id": owner,
            "created_at": item.get("created_at", ""),
            "research_data_consent": consent.get(owner, False),
            "question": trace.get("question", ""),
            "answer": item.get("content", ""),
            "intent": trace.get("intent", "question"),
            "flags": active_flags(trace),
            "models": trace.get("models", {}),
            "tokens_in": trace.get("tokens_in", 0),
            "tokens_out": trace.get("tokens_out", 0),
            "latency_ms": trace.get("latency_ms", {}),
            "retrieved_count": len(retrieved),
            "cited_count": sum(1 for chunk in retrieved if chunk.get("cited")),
            "dropped": trace.get("dropped", 0),
        }
        return summary

    def _detail(self, item: dict, consent: dict[str, bool]) -> dict:
        trace = item["trace"]
        detail = self._summary(item, consent)
        # ``number`` is the [n] the answer cites: the chunk's 1-based position in the prompt.
        detail["retrieved"] = [
            {
                "number": number,
                "source_id": chunk.get("source_id", ""),
                "title": chunk.get("title", ""),
                "dense_score": chunk.get("dense_score", 0.0),
                "rerank_score": chunk.get("rerank_score"),
                "cited": bool(chunk.get("cited")),
                "text": chunk.get("text", ""),
            }
            for number, chunk in enumerate(trace.get("retrieved", []), start=1)
        ]
        detail["guardrails"] = trace.get("guardrails", {})
        detail["search_query"] = trace.get("search_query", "")
        detail["profile"] = self._profile(detail["user_id"]) if detail["research_data_consent"] else None
        return detail

    def _profile(self, user_id: str) -> dict | None:
        profile = (self._users.get_by_id(user_id) or {}).get("profile")
        return {field: profile.get(field) for field in PROFILE_FIELDS} if profile else None
