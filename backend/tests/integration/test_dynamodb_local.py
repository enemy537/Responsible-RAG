"""Repositories against DynamoDB Local, in a private ``itest-`` table prefix."""

from responsible_rag.data import schema
from responsible_rag.data.client import get_client, get_table
from responsible_rag.data.conversations import ConversationRepository, MessageRepository
from responsible_rag.data.users import UserRepository


def test_tables_use_the_private_prefix(itest_ddb):
    names = set(get_client(itest_ddb).list_tables()["TableNames"])

    expected = {schema.physical_name(t, itest_ddb.dynamodb.table_prefix) for t in schema.TABLES}
    assert expected <= names
    assert all(n.startswith("itest-") for n in expected)


def test_user_conversation_and_message_round_trip(itest_ddb):
    users = UserRepository(get_table(schema.USERS))
    conversations = ConversationRepository(get_table(schema.CONVERSATIONS))
    messages = MessageRepository(get_table(schema.MESSAGES))

    user = users.insert({"email": "itest@example.com", "name": "I", "created_at": "2026-01-01"})
    conversation = conversations.create({"user_id": user["user_id"], "title": "t", "created_at": "2026-01-01"})
    messages.add({"conversation_id": conversation["conversation_id"], "role": "user", "content": "hi"})

    assert users.get_by_email("itest@example.com")["user_id"] == user["user_id"]
    assert conversations.get_owned(conversation["conversation_id"], user["user_id"])["title"] == "t"
    assert messages.count_for_conversation(conversation["conversation_id"]) == 1
