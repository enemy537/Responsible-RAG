"""M2: the Mongo -> DynamoDB migration script (transform, write, verify, idempotency)."""

import importlib.util
from pathlib import Path

import pytest

from responsible_rag.data import client, schema

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "migrate" / "mongo_to_dynamodb.py"
spec = importlib.util.spec_from_file_location("mongo_to_dynamodb", SCRIPT)
migrate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migrate)


class Oid:
    """Stand-in for ``bson.ObjectId`` (4-byte seconds + 8 bytes)."""

    def __init__(self, seconds: int, n: int) -> None:
        self.binary = seconds.to_bytes(4, "big") + n.to_bytes(8, "big")

    def __str__(self) -> str:
        return self.binary.hex()


T0 = 1_700_000_000
ALICE = "alice@example.org"


def mongo_data() -> dict:
    conv = Oid(T0, 1)
    admin_conv = Oid(T0, 2)
    orphan_conv = Oid(T0, 3)
    first, second, third = Oid(T0, 10), Oid(T0, 11), Oid(T0, 12)
    return {
        "users": [{"_id": Oid(T0, 100), "email": ALICE, "name": "Alice", "created_at": "2024-01-01T00:00:00+00:00"}],
        "profiles": [{"_id": Oid(T0, 101), "user_id": ALICE, "pronouns": "she/her", "literacy_comfort_ai": 3}],
        "consent": [{"_id": Oid(T0, 102), "user_id": ALICE, "research_data_consent": True}],
        "conversations": [
            {"_id": conv, "user_id": ALICE, "title": "A", "message_count": 3, "created_at": "2024-01-02T10:00:00+00:00"},
            {"_id": admin_conv, "user_id": "admin", "title": "B", "created_at": "2024-01-02T11:00:00+00:00"},
            {"_id": orphan_conv, "user_id": "gone@example.org", "title": "C", "created_at": "2024-01-02T12:00:00+00:00"},
        ],
        "messages": [
            # same created_at: ObjectId order must decide
            {"_id": second, "conversation_id": str(conv), "role": "assistant", "content": "2", "created_at": "2024-01-02T10:00:01+00:00"},
            {"_id": first, "conversation_id": str(conv), "role": "user", "content": "1", "created_at": "2024-01-02T10:00:01+00:00"},
            {"_id": third, "conversation_id": str(conv), "role": "user", "content": "3", "created_at": "2024-01-02T10:00:05+00:00", "score": 0.5},
            {"_id": Oid(T0, 13), "conversation_id": "missing", "role": "user", "content": "x", "created_at": "2024-01-02T10:00:09+00:00"},
        ],
        "feedback": [
            {"_id": Oid(T0, 20), "user_id": ALICE, "conversation_id": str(conv), "message_id": str(first), "rating": "up", "comment": None, "created_at": "2024-01-03T00:00:00+00:00"},
            {"_id": Oid(T0, 21), "user_id": None, "feedback_type": "general", "message": "hi", "created_at": "2024-01-03T00:00:01+00:00"},
            {"_id": Oid(T0, 22), "user_id": "gone@example.org", "feedback_type": "general", "message": "yo", "created_at": "2024-01-03T00:00:02+00:00"},
        ],
        "admin_alerts": [
            {"_id": Oid(T0, 30), "type": "quota", "title": "t", "message": "m", "severity": "warning", "timestamp": "2024-01-04T00:00:00+00:00", "resolved": "false"}
        ],
    }


def test_transform_remaps_users_and_inlines_profile_and_consent():
    plan = migrate.transform(mongo_data())
    (user,) = plan["items"]["users"]
    assert user["user_id"] == migrate.user_uuid(ALICE) != ALICE
    assert user["email"] == ALICE and "_id" not in user
    assert user["profile"] == {"pronouns": "she/her", "literacy_comfort_ai": 3}
    assert user["consent"] == {"research_data_consent": True}


def test_transform_rewrites_references_and_reports_skips():
    plan = migrate.transform(mongo_data())
    items, uid = plan["items"], migrate.user_uuid(ALICE)
    assert sorted(c["user_id"] for c in items["conversations"]) == sorted([uid, "admin"])
    assert plan["skipped"] == {
        "conversations:no_user": 1,
        "messages:no_conversation": 1,
        "feedback:user_dropped": 1,
    }
    fb = {f.get("message") or f.get("rating"): f for f in items["feedback"]}
    assert fb["up"]["user_id"] == uid and "comment" not in fb["up"]
    assert "user_id" not in fb["hi"] and "user_id" not in fb["yo"]
    conv_ids = {c["conversation_id"] for c in items["conversations"]}
    assert fb["up"]["conversation_id"] in conv_ids
    assert fb["up"]["message_id"] in {m["message_id"] for m in items["messages"]}
    assert len(items["alerts"]) == 1 and items["alerts"][0]["alert_id"]


def test_messages_keep_order_through_sort_key():
    messages = migrate.transform(mongo_data())["items"]["messages"]
    ordered = sorted(messages, key=lambda m: m["sort_key"])
    assert [m["content"] for m in ordered] == ["1", "2", "3"]
    assert all(m["sort_key"] == f"{m['created_at']}#{m['message_id']}" for m in messages)


def test_transform_is_deterministic():
    assert migrate.transform(mongo_data())["items"] == migrate.transform(mongo_data())["items"]


def test_write_verify_and_idempotent_rerun(ddb):
    resource = migrate.connect(ddb.dynamodb.endpoint_url or None, ddb.dynamodb.region)
    items = migrate.transform(mongo_data())["items"]
    prefix = ddb.dynamodb.table_prefix
    for _ in range(2):
        migrate.write(resource, prefix, items)
        counts = migrate.verify(resource, prefix, items)
        assert all(expected == found for expected, found in counts.values())
    assert counts["messages"] == (3, 3) and counts["users"] == (1, 1)
    # no duplicates after the re-run
    assert resource.Table(prefix + "messages").scan(Select="COUNT")["Count"] == 3
    # the app's own repositories read what the script wrote
    from responsible_rag.data.conversations import MessageRepository
    from responsible_rag.data.users import UserRepository

    user = UserRepository(client.get_table(schema.USERS, ddb)).get_by_email(ALICE)
    assert user["user_id"] == migrate.user_uuid(ALICE)
    conv = next(c for c in items["conversations"] if c["user_id"] == user["user_id"])
    page, _ = MessageRepository(client.get_table(schema.MESSAGES, ddb)).list_for_conversation(conv["conversation_id"])
    assert [m["content"] for m in page] == ["1", "2", "3"]


def test_verify_reports_missing_items(ddb):
    resource = migrate.connect(ddb.dynamodb.endpoint_url or None, ddb.dynamodb.region)
    items = migrate.transform(mongo_data())["items"]
    counts = migrate.verify(resource, ddb.dynamodb.table_prefix, items)
    assert counts["users"] == (1, 0)


def test_dry_run_does_not_touch_dynamodb(monkeypatch, capsys):
    monkeypatch.setattr(migrate, "read_mongo", lambda uri, db: mongo_data())
    monkeypatch.setattr(migrate, "connect", lambda *a: pytest.fail("dry run must not connect"))
    assert migrate.main(["--dry-run"]) == 0
    assert "dry run" in capsys.readouterr().out
