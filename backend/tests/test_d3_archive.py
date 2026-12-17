import json
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from responsible_rag.config import Settings
from responsible_rag.data.archive import archive_key

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lambdas"))
import archiver_handler  # noqa: E402

BUCKET, CONV, MSG = "archive", "conversations", "messages"


@pytest.fixture()
def aws(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")
    monkeypatch.setenv("ARCHIVE_BUCKET", BUCKET)
    monkeypatch.setenv("CONVERSATIONS_TABLE", CONV)
    monkeypatch.setenv("MESSAGES_TABLE", MSG)
    archiver_handler._archiver = None
    with mock_aws():
        s3 = boto3.client("s3")
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "us-east-2"})
        db = boto3.resource("dynamodb")
        db.create_table(
            TableName=CONV,
            KeySchema=[
                {"AttributeName": "user_id", "KeyType": "HASH"},
                {"AttributeName": "conversation_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "user_id", "AttributeType": "S"},
                {"AttributeName": "conversation_id", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        db.create_table(
            TableName=MSG,
            KeySchema=[
                {"AttributeName": "conversation_id", "KeyType": "HASH"},
                {"AttributeName": "sort_key", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "conversation_id", "AttributeType": "S"},
                {"AttributeName": "sort_key", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        yield s3, db.Table(CONV), db.Table(MSG)
    archiver_handler._archiver = None


def _record(event, user="u1", conv="c1", seq="1", **image):
    keys = {"user_id": {"S": user}, "conversation_id": {"S": conv}}
    body = {"Keys": keys, "SequenceNumber": seq}
    attrs = {k: {"S": v} if isinstance(v, str) else {"N": str(v)} for k, v in image.items()}
    if event == "REMOVE":
        body["OldImage"] = {**keys, **attrs}
    else:
        body["NewImage"] = {**keys, **attrs}
    return {"eventName": event, "dynamodb": body}


def _obj(s3, user="u1", conv="c1"):
    return json.loads(s3.get_object(Bucket=BUCKET, Key=archive_key(user, conv))["Body"].read())


def test_snapshot_has_conversation_and_ordered_messages_with_trace(aws):
    s3, conv, msg = aws
    conv.put_item(Item={"user_id": "u1", "conversation_id": "c1", "title": "Hi", "message_count": 2})
    msg.put_item(Item={"conversation_id": "c1", "sort_key": "2025-01-02#b", "role": "assistant",
                       "trace": {"score": 1}, "future_field": "x"})
    msg.put_item(Item={"conversation_id": "c1", "sort_key": "2025-01-01#a", "role": "user"})
    msg.put_item(Item={"conversation_id": "c1", "sort_key": "2025-01-03#c", "role": "user", "ttl": 5})

    out = archiver_handler.handler({"Records": [_record("INSERT")]})

    assert out == {"batchItemFailures": []}
    doc = _obj(s3)
    assert doc["conversation"]["title"] == "Hi"
    assert doc["conversation"]["message_count"] == 2
    assert [m["sort_key"] for m in doc["messages"]] == ["2025-01-01#a", "2025-01-02#b"]
    assert doc["messages"][1]["trace"] == {"score": 1}
    assert doc["messages"][1]["future_field"] == "x"


def test_idempotent_and_batch_deduplicated(aws):
    s3, conv, _ = aws
    conv.put_item(Item={"user_id": "u1", "conversation_id": "c1", "title": "Hi"})
    event = {"Records": [_record("INSERT", seq="1"), _record("MODIFY", seq="2")]}
    archiver_handler.handler(event)
    first = _obj(s3)
    assert archiver_handler.handler(event) == {"batchItemFailures": []}
    assert _obj(s3) == first


def test_ephemeral_items_are_skipped(aws):
    s3, conv, _ = aws
    conv.put_item(Item={"user_id": "u1", "conversation_id": "c1", "ttl": 99})
    archiver_handler.handler({"Records": [_record("INSERT", ttl=99)]})
    assert "Contents" not in s3.list_objects_v2(Bucket=BUCKET)


def test_remove_deletes_object(aws):
    s3, conv, _ = aws
    conv.put_item(Item={"user_id": "u1", "conversation_id": "c1"})
    archiver_handler.handler({"Records": [_record("INSERT")]})
    conv.delete_item(Key={"user_id": "u1", "conversation_id": "c1"})
    archiver_handler.handler({"Records": [_record("REMOVE")]})
    assert "Contents" not in s3.list_objects_v2(Bucket=BUCKET)


def test_stale_modify_after_delete_removes_object(aws):
    s3, conv, _ = aws
    conv.put_item(Item={"user_id": "u1", "conversation_id": "c1"})
    archiver_handler.handler({"Records": [_record("INSERT")]})
    conv.delete_item(Key={"user_id": "u1", "conversation_id": "c1"})
    archiver_handler.handler({"Records": [_record("MODIFY")]})
    assert "Contents" not in s3.list_objects_v2(Bucket=BUCKET)


def test_message_record_without_user_id_is_skipped(aws):
    record = {"eventName": "INSERT", "dynamodb": {
        "Keys": {"conversation_id": {"S": "c1"}, "sort_key": {"S": "k"}},
        "NewImage": {"conversation_id": {"S": "c1"}, "sort_key": {"S": "k"}},
        "SequenceNumber": "9"}}
    assert archiver_handler.handler({"Records": [record]}) == {"batchItemFailures": []}


def test_partial_batch_failure_reports_only_failed_conversation(aws, monkeypatch):
    s3, conv, _ = aws
    conv.put_item(Item={"user_id": "u1", "conversation_id": "ok"})
    conv.put_item(Item={"user_id": "u1", "conversation_id": "bad"})
    archiver = archiver_handler._get_archiver()
    real = archiver.sync

    def flaky(user_id, conversation_id):
        if conversation_id == "bad":
            raise RuntimeError("boom")
        return real(user_id, conversation_id)

    monkeypatch.setattr(archiver, "sync", flaky)
    event = {"Records": [_record("INSERT", conv="ok", seq="1"), _record("INSERT", conv="bad", seq="2"),
                         _record("MODIFY", conv="bad", seq="3")]}
    out = archiver_handler.handler(event)
    assert out == {"batchItemFailures": [{"itemIdentifier": "2"}, {"itemIdentifier": "3"}]}
    assert _obj(s3, conv="ok")


def test_archive_is_off_by_default():
    assert Settings().archive.enabled is False
