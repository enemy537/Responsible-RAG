"""Admin-facing user queries and mutations."""

from responsible_rag.api.errors import ForbiddenError, ValidationError
from responsible_rag.api.services.auth_service import hash_password, serialize_user
from responsible_rag.data.conversations import ConversationRepository, MessageRepository
from responsible_rag.data.erasure import erase_user_data
from responsible_rag.data.feedback import FeedbackRepository
from responsible_rag.data.users import ConsentRepository, ProfileRepository, UserRepository

_ROLE_CHOICES = ("user", "admin")


class UserService:
    """Aggregates user data across collections for the admin UI."""

    def __init__(
        self,
        *,
        users: UserRepository,
        profiles: ProfileRepository,
        consent: ConsentRepository,
        conversations: ConversationRepository,
        messages: MessageRepository,
        feedback: FeedbackRepository,
    ) -> None:
        self._users = users
        self._profiles = profiles
        self._consent = consent
        self._conversations = conversations
        self._messages = messages
        self._feedback = feedback

    # ── List / detail ─────────────────────────────────────────────────────────

    def list_users(self, search: str | None = None) -> list[dict]:
        # One Scan of conversations for every user's counts (no per-user queries).
        activity = self._conversations.activity_by_user()
        return [self._enrich(doc, activity.get(doc["user_id"], {})) for doc in self._users.search(search)]

    def get_user(self, user_id: str) -> dict:
        return self._enrich(self._users.require_by_id(user_id))

    def get_profile(self, user_id: str) -> dict:
        """Return the user's profile, redacted unless research consent is granted."""
        user = self._users.require_by_id(user_id)
        profile = user.get("profile")
        if not profile:
            return {
                "user_id": user_id,
                "has_profile": False,
                "profile_mode": "general",
                "data": None,
            }

        research_consent = bool((user.get("consent") or {}).get("research_data_consent", False))
        can_show = research_consent or profile.get("profile_mode") == "general"
        return {
            "user_id": user_id,
            "has_profile": True,
            "profile_mode": profile.get("profile_mode", "general"),
            "research_data_consent": research_consent,
            "data": {
                "preferred_name": profile.get("preferred_name"),
                **{
                    field: (profile.get(field) if can_show else None)
                    for field in (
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
                },
            },
            "redacted": not can_show,
        }

    def get_consent(self, user_id: str) -> dict:
        consent = self._users.require_by_id(user_id).get("consent")
        if not consent:
            return {"user_id": user_id, "has_consented": False}
        return {
            "user_id": user_id,
            "has_consented": consent.get("has_consented", False),
            "profile_mode": consent.get("profile_mode", "general"),
            "research_data_consent": consent.get("research_data_consent", False),
            "consented_at": consent.get("consented_at"),
            "updated_at": consent.get("updated_at"),
        }

    def list_conversations(
        self, user_id: str, limit: int = 20, cursor: str | None = None
    ) -> dict:
        """List a user's conversations; requires research-data consent."""
        user = self._users.require_by_id(user_id)
        if not (user.get("consent") or {}).get("research_data_consent", False):
            raise ForbiddenError(
                "User has not granted research data consent — conversations are private."
            )

        conversations, next_cursor = self._conversations.list_for_user(
            user_id, limit=limit, cursor=cursor
        )
        return {
            "conversations": [
                {
                    "id": conversation["conversation_id"],
                    "title": conversation.get("title", "Untitled"),
                    "profile_key": conversation.get("profile_key"),
                    "message_count": conversation.get("message_count", 0),
                    "created_at": conversation.get("created_at"),
                    "updated_at": conversation.get("updated_at"),
                }
                for conversation in conversations
            ],
            "next_cursor": next_cursor,
            "limit": limit,
        }

    def get_activity(self, user_id: str) -> dict:
        self._users.require_by_id(user_id)
        last_conversation = self._conversations.last_for_user(user_id)
        last_message = (
            self._messages.last_for_conversation(last_conversation["conversation_id"])
            if last_conversation
            else None
        )
        return {
            "conversation_count": self._conversations.count_for_user(user_id),
            "message_count": self._conversations.sum_message_count_for_user(user_id),
            "last_conversation_at": (last_conversation or {}).get("updated_at"),
            "last_message_at": (last_message or {}).get("created_at"),
        }

    # ── Statistics ────────────────────────────────────────────────────────────

    def stats(self) -> dict:
        """Aggregate platform-wide user statistics (projected Scans, no counters)."""
        users = self._users.summaries()
        profiles = [user["profile"] for user in users if user.get("profile")]
        consents = [user["consent"] for user in users if user.get("consent")]
        return {
            "total_users": len(users),
            "admin_users": sum(1 for user in users if user.get("role") == "admin"),
            "verified_users": sum(1 for user in users if user.get("verified") is True),
            "onboarding_completed": sum(
                1 for user in users if user.get("onboarding_completed") is True
            ),
            "users_with_profiles": len(profiles),
            "full_privacy_mode": sum(1 for p in profiles if p.get("profile_mode") == "full"),
            "consent_granted": sum(1 for c in consents if c.get("has_consented") is True),
            "research_data_consent": sum(
                1 for c in consents if c.get("research_data_consent") is True
            ),
            "total_conversations": self._conversations.count_all(),
            "total_messages": self._messages.count_all(),
        }

    # ── Mutations ─────────────────────────────────────────────────────────────

    def update_user(self, user_id: str, changes: dict) -> dict:
        """Apply an admin edit to a user and return the enriched result."""
        self._users.require_by_id(user_id)

        fields: dict = {}
        if changes.get("name") is not None:
            fields["name"] = changes["name"]
        if changes.get("password") is not None:
            fields["hashed_password"] = hash_password(changes["password"])
        if changes.get("role") is not None:
            if changes["role"] not in _ROLE_CHOICES:
                raise ValidationError("role must be 'user' or 'admin'")
            fields["role"] = changes["role"]
        if changes.get("verified") is not None:
            fields["verified"] = changes["verified"]
        if not fields:
            raise ValidationError("Nothing to update")

        self._users.update_by_id(user_id, fields)
        return self.get_user(user_id)

    def delete_user(self, user_id: str) -> None:
        """Delete a user and every record owned by them."""
        self._users.require_by_id(user_id)
        erase_user_data(
            user_id,
            users=self._users,
            conversations=self._conversations,
            messages=self._messages,
            feedback=self._feedback,
            delete_account=True,
        )

    # ── Internals ─────────────────────────────────────────────────────────────

    def _enrich(self, doc: dict, activity: dict | None = None) -> dict:
        """Attach profile, consent and activity aggregates to a user item."""
        user_id = doc["user_id"]
        if activity is None:
            activity = {
                "conversation_count": self._conversations.count_for_user(user_id),
                "message_count": self._conversations.sum_message_count_for_user(user_id),
            }
        profile = doc.get("profile")
        consent = doc.get("consent")
        return {
            **serialize_user(doc),
            "has_profile": bool(profile),
            "profile_mode": (profile or {}).get("profile_mode", "general"),
            "has_consent": bool(consent),
            "research_data_consent": (consent or {}).get("research_data_consent", False),
            "conversation_count": (activity or {}).get("conversation_count", 0),
            "message_count": (activity or {}).get("message_count", 0),
        }
