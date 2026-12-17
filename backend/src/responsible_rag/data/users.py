"""Users table: the account plus its inline ``profile`` and ``consent`` maps.

The old ``profiles`` and ``consent`` collections are attributes of the user item,
so one ``GetItem`` returns the account, the demographic profile and the consent
choices. ``ProfileRepository`` and ``ConsentRepository`` are thin views over it.
"""

import logging
from datetime import UTC, datetime

from responsible_rag.data import _ddb
from responsible_rag.data.ids import new_uuid
from responsible_rag.errors import NotFoundError

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


class UserRepository:
    """Accounts, keyed by ``user_id`` (UUID), looked up by email through a GSI."""

    def __init__(self, table) -> None:
        self._table = table

    def get_by_id(self, user_id: str) -> dict | None:
        if not user_id:
            return None
        return _ddb.get_item(self._table, {"user_id": user_id})

    def require_by_id(self, user_id: str) -> dict:
        user = self.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user

    def get_by_email(
        self,
        email: str,
        *,
        provider: str | None = None,
        reset_token: str | None = None,
    ) -> dict | None:
        response = self._table.query(
            IndexName="email_index",
            KeyConditionExpression="email = :email",
            ExpressionAttributeValues={":email": email},
        )
        for item in map(_ddb.from_ddb, response["Items"]):
            if provider is not None and item.get("provider") != provider:
                continue
            if reset_token is not None and item.get("reset_token") != reset_token:
                continue
            return item
        return None

    def search(self, term: str | None = None) -> list[dict]:
        """Every user (optionally filtered by name or email), newest first. A full Scan."""
        users = _ddb.scan_all(self._table)
        needle = (term or "").strip().lower()
        if needle:
            users = [
                user
                for user in users
                if needle in str(user.get("name") or "").lower()
                or needle in str(user.get("email") or "").lower()
            ]
        users.sort(key=lambda user: user.get("created_at") or "", reverse=True)
        return users

    def insert(self, doc: dict) -> dict:
        """Store a new user and return it with its generated ``user_id``.

        DynamoDB cannot enforce a unique email: callers check ``get_by_email`` first.
        """
        user = {**doc, "user_id": new_uuid()}
        self._table.put_item(
            Item=_ddb.to_ddb(user), ConditionExpression="attribute_not_exists(user_id)"
        )
        return user

    def update_by_id(self, user_id: str, fields: dict) -> bool:
        """Set (or, for ``None`` values, remove) attributes; ``False`` if no such user."""
        if not user_id:
            return False
        return _ddb.update_item(self._table, {"user_id": user_id}, fields) is not None

    def update_by_email(self, email: str, fields: dict) -> bool:
        user = self.get_by_email(email)
        return user is not None and self.update_by_id(user["user_id"], fields)

    def consume_verification(self, email: str, jti: str) -> bool:
        """Atomically mark verified iff ``jti`` is the outstanding token; clears it."""
        user = self.get_by_email(email)
        if user is None:
            return False
        updated = _ddb.update_item(
            self._table,
            {"user_id": user["user_id"]},
            {"verified": True, "verification_jti": None},
            condition="verification_jti = :jti AND (attribute_not_exists(verified) OR verified <> :yes)",
            values={":jti": jti, ":yes": True},
        )
        return updated is not None

    def delete_by_id(self, user_id: str) -> bool:
        deleted = self._table.delete_item(Key={"user_id": user_id}, ReturnValues="ALL_OLD")
        return "Attributes" in deleted

    def clear_personal_data(self, user_id: str) -> None:
        """Remove the inline profile, consent and cached prompt (keeps the account)."""
        _ddb.update_item(
            self._table,
            {"user_id": user_id},
            {"profile": None, "consent": None, "profile_prompt": None},
        )

    def summaries(self) -> list[dict]:
        """Projected Scan for admin statistics (no counters are kept)."""
        return _ddb.scan_all(
            self._table,
            ProjectionExpression="user_id, #role, verified, onboarding_completed, "
            "#profile.profile_mode, #consent.has_consented, #consent.research_data_consent",
            ExpressionAttributeNames={"#role": "role", "#profile": "profile", "#consent": "consent"},
        )


class _InlineMap:
    """Shared logic for a map attribute stored on the user item."""

    attribute = ""

    def __init__(self, table) -> None:
        self._table = table

    def _user(self, user_id: str) -> dict | None:
        return _ddb.get_item(self._table, {"user_id": user_id}) if user_id else None

    def get(self, user_id: str) -> dict | None:
        user = self._user(user_id)
        data = (user or {}).get(self.attribute)
        return {**data, "user_id": user_id} if data else None

    def _write(self, user_id: str, data: dict) -> dict:
        updated = _ddb.update_item(self._table, {"user_id": user_id}, {self.attribute: data})
        if updated is None:
            raise NotFoundError("User not found")
        return {**data, "user_id": user_id}

    def delete(self, user_id: str) -> int:
        updated = _ddb.update_item(self._table, {"user_id": user_id}, {self.attribute: None})
        return 1 if updated is not None else 0


class ProfileRepository(_InlineMap):
    """The demographic profile (``users.profile``)."""

    attribute = "profile"

    def upsert(self, user_id: str, data: dict) -> dict:
        """Merge *data* into the user's profile, creating it when absent."""
        now = _now()
        current = (self._user(user_id) or {}).get("profile")
        if current:
            merged = {**current, **data, "updated_at": now}
        else:
            merged = {**data, "created_at": now, "updated_at": now}
        return self._write(user_id, merged)

    def get_with_prompt(self, user_id: str) -> tuple[dict | None, dict | None]:
        """The profile and its stored audience prompt (``users.profile_prompt``), in one read."""
        user = self._user(user_id) or {}
        profile = user.get("profile")
        return ({**profile, "user_id": user_id} if profile else None), user.get("profile_prompt")

    def save_prompt(self, user_id: str, record: dict) -> None:
        """Store the generated audience prompt next to the profile it was built from."""
        _ddb.update_item(self._table, {"user_id": user_id}, {"profile_prompt": record})


class ConsentRepository(_InlineMap):
    """Consent and privacy choices (``users.consent``)."""

    attribute = "consent"

    def has_research_consent(self, user_id: str) -> bool:
        return bool((self.get(user_id) or {}).get("research_data_consent", False))

    def has_chat_history_consent(self, user_id: str, default: bool = True) -> bool:
        """Whether the user allows their conversations to be stored.

        Users with no value for it (no consent record, or one written before this
        flag existed) fall back to *default*.
        """
        value = (self.get(user_id) or {}).get("chat_history_consent")
        return default if value is None else bool(value)

    def upsert(self, user_id: str, data: dict) -> dict:
        """Merge *data* into the user's consent record, creating it when absent."""
        now = _now()
        current = (self._user(user_id) or {}).get("consent")
        if current:
            merged = {**current, **data, "updated_at": now}
        else:
            merged = {**data, "has_consented": True, "consented_at": now, "updated_at": now}
        return self._write(user_id, merged)


def clear_profile_prompts() -> int:
    """Drop every stored audience prompt; each is rebuilt on the user's next turn.

    Called when the profiles knowledge base changes, since prompts embed its evidence.
    """
    from responsible_rag.data import schema
    from responsible_rag.data.client import get_table

    table = get_table(schema.USERS)
    stale = _ddb.scan_all(
        table, ProjectionExpression="user_id", FilterExpression="attribute_exists(profile_prompt)"
    )
    for item in stale:
        _ddb.update_item(table, {"user_id": item["user_id"]}, {"profile_prompt": None})
    return len(stale)


def refresh_profile_prompts() -> None:
    """:func:`clear_profile_prompts`, logged and never raising (an optimisation only)."""
    try:
        cleared = clear_profile_prompts()
        logger.info("Profiles knowledge base changed: cleared %d stored audience prompts", cleared)
    except Exception as exc:
        logger.warning("Could not clear stored audience prompts: %s", exc)
