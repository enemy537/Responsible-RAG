"""DynamoDB repositories (task D1). Runs on moto; set TEST_DYNAMODB_ENDPOINT for DynamoDB Local."""

import time

import pytest
from fastapi.testclient import TestClient

from responsible_rag.api.errors import NotFoundError, ValidationError
from responsible_rag.data import schema
from responsible_rag.data.alerts import AlertRepository
from responsible_rag.data.client import get_table
from responsible_rag.data.conversations import ConversationRepository, MessageRepository
from responsible_rag.data.erasure import erase_user_data
from responsible_rag.data.feedback import FeedbackRepository
from responsible_rag.data.ids import new_ulid
from responsible_rag.data.rate_limits import RateLimitRepository
from responsible_rag.data.sources import SourceRepository
from responsible_rag.data.users import ConsentRepository, ProfileRepository, UserRepository


@pytest.fixture()
def repos(ddb):
    class Repos:
        users = UserRepository(get_table(schema.USERS))
        profiles = ProfileRepository(get_table(schema.USERS))
        consent = ConsentRepository(get_table(schema.USERS))
        conversations = ConversationRepository(get_table(schema.CONVERSATIONS))
        messages = MessageRepository(get_table(schema.MESSAGES))
        sources = SourceRepository(get_table(schema.SOURCES))
        feedback = FeedbackRepository(get_table(schema.FEEDBACK))
        alerts = AlertRepository(get_table(schema.ALERTS))
        limits = RateLimitRepository(get_table(schema.RATE_LIMITS))

    return Repos


def new_user(repos, email="a@example.com", **extra) -> dict:
    return repos.users.insert({"email": email, "name": "A", "created_at": "2026-01-01", **extra})


class TestSchema:
    def test_bootstrap_is_idempotent(self, ddb):
        assert schema.bootstrap_tables(ddb) == []

    def test_ulids_sort_by_creation_time(self):
        first = new_ulid()
        time.sleep(0.002)
        assert len(first) == 26 and first < new_ulid()


class TestUsers:
    def test_user_id_is_a_uuid_and_email_is_a_gsi(self, repos):
        user = new_user(repos)

        assert len(user["user_id"]) == 36
        assert repos.users.get_by_email("a@example.com")["user_id"] == user["user_id"]
        assert repos.users.get_by_email("nobody@example.com") is None

    def test_get_by_email_filters_provider_and_reset_token(self, repos):
        new_user(repos, provider="email", reset_token="tok")

        assert repos.users.get_by_email("a@example.com", provider="google") is None
        assert repos.users.get_by_email("a@example.com", reset_token="other") is None
        assert repos.users.get_by_email("a@example.com", provider="email", reset_token="tok")

    def test_update_sets_and_removes_fields(self, repos):
        user = new_user(repos, reset_token="tok")

        assert repos.users.update_by_id(user["user_id"], {"name": "B", "reset_token": None})
        stored = repos.users.get_by_id(user["user_id"])
        assert stored["name"] == "B" and "reset_token" not in stored

    def test_update_never_creates_a_user(self, repos):
        assert repos.users.update_by_id("missing", {"name": "x"}) is False
        assert repos.users.update_by_email("missing@example.com", {"name": "x"}) is False
        assert repos.users.get_by_id("missing") is None

    def test_verification_token_is_single_use(self, repos):
        new_user(repos, verification_jti="j1", verified=False)

        assert repos.users.consume_verification("a@example.com", "wrong") is False
        assert repos.users.consume_verification("a@example.com", "j1") is True
        assert repos.users.consume_verification("a@example.com", "j1") is False
        assert repos.users.get_by_email("a@example.com")["verified"] is True

    def test_search_matches_name_or_email_newest_first(self, repos):
        new_user(repos, "old@example.com", created_at="2025-01-01")
        new_user(repos, "new@example.com", created_at="2026-01-01", name="Zed")

        assert [u["email"] for u in repos.users.search()] == ["new@example.com", "old@example.com"]
        assert [u["email"] for u in repos.users.search("ZED")] == ["new@example.com"]

    def test_profile_and_consent_are_inline_on_the_user(self, repos):
        user_id = new_user(repos)["user_id"]

        repos.profiles.upsert(user_id, {"age_range": "65_plus"})
        repos.profiles.upsert(user_id, {"pronouns": "she/her"})
        repos.consent.upsert(user_id, {"research_data_consent": True})

        stored = repos.users.get_by_id(user_id)
        assert stored["profile"]["age_range"] == "65_plus"
        assert stored["profile"]["pronouns"] == "she/her"
        assert stored["consent"]["has_consented"] is True
        assert repos.profiles.get(user_id)["user_id"] == user_id
        assert repos.consent.has_research_consent(user_id) is True

    def test_profile_upsert_for_unknown_user_is_not_found(self, repos):
        with pytest.raises(NotFoundError):
            repos.profiles.upsert("missing", {"age_range": "x"})

    def test_summaries_project_only_what_stats_need(self, repos):
        user_id = new_user(repos, role="admin", hashed_password="secret")["user_id"]
        repos.profiles.upsert(user_id, {"profile_mode": "full", "age_range": "x"})

        (summary,) = repos.users.summaries()
        assert summary["role"] == "admin"
        assert summary["profile"] == {"profile_mode": "full"}
        assert "hashed_password" not in summary


class TestConversationsAndMessages:
    def make_conversation(self, repos, user_id="u1", title="T"):
        return repos.conversations.create(
            {"user_id": user_id, "title": title, "message_count": 0, "updated_at": new_ulid()}
        )

    def test_conversations_list_newest_updated_first_with_cursor(self, repos):
        created = []
        for index in range(5):
            created.append(self.make_conversation(repos, title=f"c{index}"))
            time.sleep(0.002)
        repos.conversations.rename(created[0]["conversation_id"], "u1", "touched")

        first, cursor = repos.conversations.list_for_user("u1", limit=2)
        second, cursor2 = repos.conversations.list_for_user("u1", limit=2, cursor=cursor)
        third, cursor3 = repos.conversations.list_for_user("u1", limit=2, cursor=cursor2)

        titles = [c["title"] for c in first + second + third]
        assert titles == ["touched", "c4", "c3", "c2", "c1"]
        assert cursor is not None and cursor3 is None

    def test_a_cursor_cannot_cross_users(self, repos):
        for _ in range(3):
            self.make_conversation(repos, "u1")
        self.make_conversation(repos, "u2")
        _, cursor = repos.conversations.list_for_user("u1", limit=1)

        with pytest.raises(ValidationError):
            repos.conversations.list_for_user("u2", limit=1, cursor=cursor)
        with pytest.raises(ValidationError):
            repos.conversations.list_for_user("u1", limit=1, cursor="not-a-cursor")

    def test_ownership_is_enforced(self, repos):
        conversation = self.make_conversation(repos, "u1")
        conversation_id = conversation["conversation_id"]

        assert repos.conversations.get_owned(conversation_id, "u2") is None
        assert repos.conversations.get_owned("", "u1") is None
        with pytest.raises(NotFoundError):
            repos.conversations.rename(conversation_id, "u2", "x")
        assert repos.conversations.delete(conversation_id, "u2") is False
        assert repos.conversations.delete(conversation_id, "u1") is True

    def test_record_turn_bumps_the_count_and_never_creates_items(self, repos):
        conversation_id = self.make_conversation(repos)["conversation_id"]

        repos.conversations.record_turn("u1", conversation_id, memory={"s": 1.5}, last_message="hi")
        repos.conversations.record_turn("u1", "ghost", memory={}, last_message="x")

        stored = repos.conversations.require_owned(conversation_id, "u1")
        assert stored["message_count"] == 2
        assert stored["memory"] == {"s": 1.5}
        assert repos.conversations.count_for_user("u1") == 1
        assert repos.conversations.sum_message_count_for_user("u1") == 2

    def test_messages_page_oldest_first_by_cursor(self, repos):
        for index in range(5):
            repos.messages.add(
                {"conversation_id": "c1", "content": f"m{index}", "created_at": f"2026-01-01T00:00:0{index}"}
            )

        page1, cursor = repos.messages.list_for_conversation("c1", limit=2)
        page2, cursor2 = repos.messages.list_for_conversation("c1", limit=2, cursor=cursor)
        page3, cursor3 = repos.messages.list_for_conversation("c1", limit=2, cursor=cursor2)

        assert [m["content"] for m in page1 + page2 + page3] == ["m0", "m1", "m2", "m3", "m4"]
        assert cursor3 is None
        assert [m["content"] for m in repos.messages.recent_for_conversation("c1", 2)] == ["m3", "m4"]
        assert repos.messages.last_for_conversation("c1")["content"] == "m4"
        assert repos.messages.count_for_conversation("c1") == 5

    def test_same_timestamp_messages_keep_insertion_order(self, repos):
        for text in ("a", "b", "c"):
            repos.messages.add({"conversation_id": "c1", "content": text, "created_at": "t"})
            time.sleep(0.002)

        page, _ = repos.messages.list_for_conversation("c1")
        assert [m["content"] for m in page] == ["a", "b", "c"]

    def test_citations_with_floats_round_trip(self, repos):
        repos.messages.add(
            {"conversation_id": "c1", "citations": [{"score": 0.25, "n": 1}], "created_at": "t"}
        )

        (message,), _ = repos.messages.list_for_conversation("c1")
        assert message["citations"] == [{"score": 0.25, "n": 1}]

    def test_ttl_items_are_hidden_once_expired(self, repos):
        repos.messages.add({"conversation_id": "c1", "created_at": "t1"}, ttl_seconds=-5)
        repos.messages.add({"conversation_id": "c1", "created_at": "t2"}, ttl_seconds=3600)
        repos.messages.add({"conversation_id": "c1", "created_at": "t3"})

        page, _ = repos.messages.list_for_conversation("c1")
        assert [m["created_at"] for m in page] == ["t2", "t3"]
        assert repos.messages.count_for_conversation("c1") == 2

    def test_filtered_pages_still_fill_up(self, repos):
        for index in range(6):
            repos.messages.add(
                {"conversation_id": "c1", "content": str(index), "created_at": f"t{index}"},
                ttl_seconds=-5 if index % 2 == 0 else None,
            )

        page, cursor = repos.messages.list_for_conversation("c1", limit=2)
        assert [m["content"] for m in page] == ["1", "3"]


class TestCascadeDeletes:
    def seed_user(self, repos, conversations=30):
        user = new_user(repos)
        user_id = user["user_id"]
        repos.profiles.upsert(user_id, {"age_range": "x"})
        repos.consent.upsert(user_id, {"research_data_consent": True})
        ids = []
        for _ in range(conversations):
            conversation = repos.conversations.create({"user_id": user_id, "updated_at": "t"})
            cid = conversation["conversation_id"]
            ids.append(cid)
            repos.messages.add({"conversation_id": cid, "created_at": "t"})
            repos.feedback.add({"conversation_id": cid, "user_id": user_id, "rating": "up"})
        repos.feedback.add({"user_id": user_id, "message": "general"})
        return user_id, ids

    def erase(self, repos, user_id, delete_account):
        erase_user_data(
            user_id,
            users=repos.users,
            conversations=repos.conversations,
            messages=repos.messages,
            feedback=repos.feedback,
            delete_account=delete_account,
        )

    def test_erasing_a_user_removes_everything_including_feedback(self, repos):
        user_id, ids = self.seed_user(repos)  # 30 > the 25-item BatchWriteItem limit
        other_id, _ = self.seed_user(repos, conversations=1)

        self.erase(repos, user_id, delete_account=True)

        assert repos.users.get_by_id(user_id) is None
        assert repos.conversations.ids_for_user(user_id) == []
        assert all(repos.messages.count_for_conversation(cid) == 0 for cid in ids)
        remaining = repos.feedback.list_recent()[0]
        assert {item["user_id"] for item in remaining} == {other_id}
        assert repos.conversations.count_for_user(other_id) == 1

    def test_erasure_without_account_deletion_keeps_the_user(self, repos):
        user_id, _ = self.seed_user(repos, conversations=2)

        self.erase(repos, user_id, delete_account=False)

        stored = repos.users.get_by_id(user_id)
        assert stored is not None and "profile" not in stored and "consent" not in stored
        assert repos.conversations.count_for_user(user_id) == 0

    def test_erasure_also_removes_conversations_past_their_ttl(self, repos):
        user_id = new_user(repos)["user_id"]
        conversation = repos.conversations.create(
            {"user_id": user_id, "updated_at": "t"}, ttl_seconds=-5
        )
        cid = conversation["conversation_id"]
        repos.messages.add({"conversation_id": cid, "created_at": "t"}, ttl_seconds=-5)

        self.erase(repos, user_id, delete_account=True)

        assert repos.conversations._table.scan()["Items"] == []
        assert repos.messages._table.scan()["Items"] == []

    def test_deleting_one_conversations_feedback(self, repos):
        repos.feedback.add({"conversation_id": "c1", "rating": "up"})
        repos.feedback.add({"conversation_id": "c2", "rating": "down"})

        assert repos.feedback.delete_for_conversation("c1") == 1
        assert [f["conversation_id"] for f in repos.feedback.list_recent()[0]] == ["c2"]


class TestSources:
    def test_catalog_lifecycle(self, repos):
        created = repos.sources.create({"title": "Paper", "kb": "rag"})
        source_id = created["source_id"]

        assert repos.sources.get(source_id)["status"] == "processing"
        repos.sources.set_reference(
            source_id,
            original_filename="paper.pdf",
            sha256="abc",
            size_bytes=1234,
            content_type="application/pdf",
            url=None,
        )
        repos.sources.set_status(source_id, "indexed", chunk_count=7)

        stored = repos.sources.get(source_id)
        assert stored["status"] == "indexed" and stored["chunk_count"] == 7
        assert stored["original_filename"] == "paper.pdf" and "url" not in stored
        assert stored["ingested_at"]
        assert repos.sources.find_by_sha256("abc")["source_id"] == source_id
        assert repos.sources.find_by_sha256("zzz") is None

    def test_failures_record_a_truncated_message(self, repos):
        source_id = repos.sources.create({"title": "T"})["source_id"]

        repos.sources.set_status(source_id, "error", error_message="x" * 900)

        stored = repos.sources.get(source_id)
        assert stored["status"] == "error" and len(stored["error_message"]) == 500

    def test_set_reference_rejects_unknown_fields(self, repos):
        source_id = repos.sources.create({"title": "T"})["source_id"]

        with pytest.raises(ValueError):
            repos.sources.set_reference(source_id, path="/tmp/raw.pdf")

    def test_update_delete_and_listing_by_kb(self, repos):
        rag = repos.sources.create({"title": "A", "kb": "rag"})["source_id"]
        repos.sources.create({"title": "B", "kb": "profiles"})

        assert repos.sources.update(rag, {"title": "A2"})["title"] == "A2"
        assert repos.sources.update("ghost", {"title": "x"}) is None
        assert [s["title"] for s in repos.sources.list_all("rag")] == ["A2"]
        assert len(repos.sources.list_all()) == 2
        assert repos.sources.delete(rag) is True
        assert repos.sources.delete(rag) is False


class TestAlertsAndLimits:
    def test_alerts_resolve_and_count(self, repos):
        first = repos.alerts.create(type="ingest", title="Failed", message="boom")
        repos.alerts.create(type="dlq", title="DLQ", message="msg")

        assert repos.alerts.count_unresolved() == 2
        repos.alerts.resolve(first["alert_id"])
        assert repos.alerts.count_unresolved() == 1
        assert len(repos.alerts.list_recent()) == 2
        with pytest.raises(NotFoundError):
            repos.alerts.resolve("ghost")

    def test_rate_limit_counter_is_atomic_per_window(self, repos):
        assert [repos.limits.hit("u1", "hour:1", 3600) for _ in range(3)] == [1, 2, 3]
        assert repos.limits.hit("u1", "hour:2", 3600) == 1
        assert repos.limits.hit("u2", "hour:1", 3600) == 1


class TestCursorContractOverHttp:
    def test_conversations_and_messages_use_next_cursor(self, repos):
        from responsible_rag.api import create_app
        from responsible_rag.api.security import get_current_user

        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: {"sub": "u1", "role": "user"}
        for index in range(3):
            conversation = repos.conversations.create(
                {"user_id": "u1", "title": f"c{index}", "updated_at": new_ulid()}
            )
            repos.messages.add(
                {
                    "conversation_id": conversation["conversation_id"],
                    "role": "user",
                    "content": "hi",
                    "created_at": "2026-01-01T00:00:00",
                }
            )
            time.sleep(0.002)

        with TestClient(app) as client:
            page1 = client.get("/api/v1/chat/conversations", params={"limit": 2}).json()
            page2 = client.get(
                "/api/v1/chat/conversations",
                params={"limit": 2, "cursor": page1["next_cursor"]},
            ).json()
            first_id = page1["conversations"][0]["id"]
            messages = client.get(f"/api/v1/chat/conversations/{first_id}/messages").json()
            bad = client.get("/api/v1/chat/conversations", params={"cursor": "junk"})

        assert [c["title"] for c in page1["conversations"]] == ["c2", "c1"]
        assert [c["title"] for c in page2["conversations"]] == ["c0"]
        assert page2["next_cursor"] is None and "total" not in page1
        assert [m["content"] for m in messages["messages"]] == ["hi"]
        assert messages["next_cursor"] is None
        assert bad.status_code == 400
