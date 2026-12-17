"""DynamoDB table definitions: the single source of truth.

``bootstrap_tables()`` creates these tables locally (DynamoDB Local, tests).
Terraform (task C3) mirrors this file one-to-one for AWS, so keep it plain.
Every key attribute is a string. All tables are on-demand (``PAY_PER_REQUEST``)
and every secondary index projects all attributes.

    table          partition key   sort key                 indexes
    -------------  --------------  -----------------------  --------------------------------
    users          user_id         -                        GSI email_index(email)
    conversations  user_id         conversation_id (ULID)   LSI updated_at_index(updated_at)
    messages       conversation_id sort_key                 -  (sort_key = created_at#message_id)
    sources        source_id       -                        -
    feedback       feedback_id     -                        GSI conversation_id_index, GSI user_id_index
    alerts         alert_id        -                        -
    rate_limits    limit_key       -                        -  (limit_key = user_id#window)

Tables with ``ttl_attribute`` expire items once that epoch-seconds attribute
passes. ``conversations`` and ``messages`` set ``ttl`` (+1 h) for users without
chat-history consent; ``rate_limits`` sets it to the end of the window.
"""

from dataclasses import dataclass

from responsible_rag.config import Settings, get_settings


@dataclass(frozen=True)
class Index:
    name: str
    hash_key: str
    range_key: str | None = None


@dataclass(frozen=True)
class Table:
    name: str
    hash_key: str
    range_key: str | None = None
    gsis: tuple[Index, ...] = ()
    lsis: tuple[Index, ...] = ()
    ttl_attribute: str | None = None


USERS = Table("users", "user_id", gsis=(Index("email_index", "email"),))
CONVERSATIONS = Table(
    "conversations",
    "user_id",
    "conversation_id",
    lsis=(Index("updated_at_index", "user_id", "updated_at"),),
    ttl_attribute="ttl",
)
MESSAGES = Table("messages", "conversation_id", "sort_key", ttl_attribute="ttl")
SOURCES = Table("sources", "source_id")
FEEDBACK = Table(
    "feedback",
    "feedback_id",
    gsis=(Index("conversation_id_index", "conversation_id"), Index("user_id_index", "user_id")),
)
ALERTS = Table("alerts", "alert_id")
RATE_LIMITS = Table("rate_limits", "limit_key", ttl_attribute="ttl")

TABLES: tuple[Table, ...] = (USERS, CONVERSATIONS, MESSAGES, SOURCES, FEEDBACK, ALERTS, RATE_LIMITS)


def physical_name(table: Table, prefix: str = "") -> str:
    return f"{prefix}{table.name}"


def create_table_args(table: Table, prefix: str = "") -> dict:
    """Keyword arguments for ``create_table`` (boto3 client or resource)."""
    key_schema = [{"AttributeName": table.hash_key, "KeyType": "HASH"}]
    if table.range_key:
        key_schema.append({"AttributeName": table.range_key, "KeyType": "RANGE"})

    def index_schema(index: Index) -> list[dict]:
        schema = [{"AttributeName": index.hash_key, "KeyType": "HASH"}]
        if index.range_key:
            schema.append({"AttributeName": index.range_key, "KeyType": "RANGE"})
        return schema

    attributes = {table.hash_key, *([table.range_key] if table.range_key else [])}
    for index in (*table.gsis, *table.lsis):
        attributes.add(index.hash_key)
        if index.range_key:
            attributes.add(index.range_key)

    args: dict = {
        "TableName": physical_name(table, prefix),
        "KeySchema": key_schema,
        "AttributeDefinitions": [
            {"AttributeName": name, "AttributeType": "S"} for name in sorted(attributes)
        ],
        "BillingMode": "PAY_PER_REQUEST",
    }
    if table.gsis:
        args["GlobalSecondaryIndexes"] = [
            {
                "IndexName": index.name,
                "KeySchema": index_schema(index),
                "Projection": {"ProjectionType": "ALL"},
            }
            for index in table.gsis
        ]
    if table.lsis:
        args["LocalSecondaryIndexes"] = [
            {
                "IndexName": index.name,
                "KeySchema": index_schema(index),
                "Projection": {"ProjectionType": "ALL"},
            }
            for index in table.lsis
        ]
    return args


def bootstrap_tables(settings: Settings | None = None) -> list[str]:
    """Create every missing table (and its TTL setting); return the names created.

    Idempotent. For local development and tests: on AWS Terraform owns the tables.
    """
    from responsible_rag.data.client import get_client

    settings = settings or get_settings()
    prefix = settings.dynamodb.table_prefix
    client = get_client(settings)
    existing = set(client.list_tables()["TableNames"])

    created: list[str] = []
    for table in TABLES:
        name = physical_name(table, prefix)
        if name in existing:
            continue
        client.create_table(**create_table_args(table, prefix))
        client.get_waiter("table_exists").wait(TableName=name)
        if table.ttl_attribute:
            client.update_time_to_live(
                TableName=name,
                TimeToLiveSpecification={"Enabled": True, "AttributeName": table.ttl_attribute},
            )
        created.append(name)
    return created


if __name__ == "__main__":  # used by the local compose `tables` service
    print("created:", bootstrap_tables() or "nothing (all tables exist)")
