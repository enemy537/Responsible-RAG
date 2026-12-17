"""Small DynamoDB helpers shared by the repositories."""

import base64
import json
import time
from collections.abc import Iterable
from decimal import Decimal

from botocore.exceptions import ClientError

from responsible_rag.errors import ValidationError


def now_epoch() -> int:
    return int(time.time())


# ── Value conversion ──────────────────────────────────────────────────────────


def to_ddb(value):
    """Make *value* storable: floats become ``Decimal``, ``None`` map entries are dropped."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: to_ddb(item) for key, item in value.items() if item is not None}
    if isinstance(value, (list, tuple)):
        return [to_ddb(item) for item in value]
    return value


def from_ddb(value):
    """Inverse of :func:`to_ddb`: ``Decimal`` becomes ``int`` or ``float``."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {key: from_ddb(item) for key, item in value.items()}
    if isinstance(value, list):
        return [from_ddb(item) for item in value]
    return value


# ── Cursors ───────────────────────────────────────────────────────────────────


def encode_cursor(key: dict | None) -> str | None:
    """Opaque URL-safe token for a ``LastEvaluatedKey`` (``None`` = no more pages)."""
    if not key:
        return None
    return base64.urlsafe_b64encode(json.dumps(key).encode()).decode()


def decode_cursor(cursor: str | None) -> dict | None:
    if not cursor:
        return None
    try:
        key = json.loads(base64.urlsafe_b64decode(cursor.encode()))
    except ValueError:
        raise ValidationError("Invalid cursor") from None
    if not isinstance(key, dict):
        raise ValidationError("Invalid cursor")
    return key


# ── Reads ─────────────────────────────────────────────────────────────────────


def get_item(table, key: dict) -> dict | None:
    item = table.get_item(Key=key, ConsistentRead=True).get("Item")
    return from_ddb(item) if item else None


def live(item: dict | None) -> dict | None:
    """Treat an item past its ``ttl`` as gone (DynamoDB deletes expired items lazily)."""
    if item is not None and item.get("ttl") is not None and item["ttl"] <= now_epoch():
        return None
    return item


LIVE_FILTER = {
    "FilterExpression": "attribute_not_exists(#ttl) OR #ttl > :now",
    "ExpressionAttributeNames": {"#ttl": "ttl"},
    "ExpressionAttributeValues": {":now": 0},  # ":now" is filled per call
}


def _with_live_filter(kwargs: dict) -> dict:
    kwargs = dict(kwargs)
    kwargs["FilterExpression"] = LIVE_FILTER["FilterExpression"]
    kwargs["ExpressionAttributeNames"] = {
        **kwargs.get("ExpressionAttributeNames", {}),
        **LIVE_FILTER["ExpressionAttributeNames"],
    }
    kwargs["ExpressionAttributeValues"] = {
        **kwargs.get("ExpressionAttributeValues", {}),
        ":now": now_epoch(),
    }
    return kwargs


def query_page(
    table, *, limit: int, cursor: str | None, partition: tuple[str, str], **kwargs
) -> tuple[list[dict], str | None]:
    """One cursor page of a query, hiding items past their ``ttl``.

    ``partition`` is the ``(key name, value)`` being queried; a cursor minted for a
    different partition (another user's) is rejected.

    Returns ``(items, next_cursor)``. ``next_cursor`` is ``None`` on the last page.
    A filter applies after DynamoDB's ``Limit``, so this keeps reading until the
    page is full or the partition is exhausted.
    """
    start = decode_cursor(cursor)
    if start and start.get(partition[0]) != partition[1]:
        raise ValidationError("Invalid cursor")
    items: list[dict] = []
    last_key = None
    while len(items) < limit:
        params = _with_live_filter({**kwargs, "Limit": limit - len(items)})
        if start:
            params["ExclusiveStartKey"] = start
        try:
            response = table.query(**params)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ValidationException" and cursor:
                raise ValidationError("Invalid cursor") from None
            raise
        items.extend(from_ddb(item) for item in response["Items"])
        last_key = response.get("LastEvaluatedKey")
        if not last_key:
            break
        start = last_key
    return items, encode_cursor(last_key)


def query_all(table, *, include_expired: bool = False, **kwargs) -> list[dict]:
    """Every item matching a query (follows ``LastEvaluatedKey``).

    Items past their ``ttl`` are hidden unless *include_expired* (erasure must
    also remove items DynamoDB has not yet reaped).
    """
    items: list[dict] = []
    start = None
    while True:
        params = dict(kwargs) if include_expired else _with_live_filter(kwargs)
        if start:
            params["ExclusiveStartKey"] = start
        response = table.query(**params)
        items.extend(from_ddb(item) for item in response["Items"])
        start = response.get("LastEvaluatedKey")
        if not start:
            return items


def count_query(table, **kwargs) -> int:
    """Number of live items matching a query."""
    total = 0
    start = None
    while True:
        params = _with_live_filter({**kwargs, "Select": "COUNT"})
        if start:
            params["ExclusiveStartKey"] = start
        response = table.query(**params)
        total += response["Count"]
        start = response.get("LastEvaluatedKey")
        if not start:
            return total


def scan_all(table, **kwargs) -> list[dict]:
    items: list[dict] = []
    start = None
    while True:
        params = dict(kwargs)
        if start:
            params["ExclusiveStartKey"] = start
        response = table.scan(**params)
        items.extend(from_ddb(item) for item in response["Items"])
        start = response.get("LastEvaluatedKey")
        if not start:
            return items


def count_scan(table, **kwargs) -> int:
    total = 0
    start = None
    while True:
        params = {**kwargs, "Select": "COUNT"}
        if start:
            params["ExclusiveStartKey"] = start
        response = table.scan(**params)
        total += response["Count"]
        start = response.get("LastEvaluatedKey")
        if not start:
            return total


# ── Writes ────────────────────────────────────────────────────────────────────


def update_item(
    table,
    key: dict,
    fields: dict | None = None,
    *,
    add: dict | None = None,
    condition: str | None = None,
    names: dict | None = None,
    values: dict | None = None,
) -> dict | None:
    """``UpdateItem`` that never creates the item; returns the new item.

    ``fields`` are SET (a ``None`` value REMOVEs the attribute); ``add`` increments
    numbers. Returns ``None`` when the item is missing or *condition* (an extra
    ``ConditionExpression`` using *names*/*values*) is not met.
    """
    hash_key = next(iter(key))
    expr_names = {"#pk": hash_key, **(names or {})}
    expr_values = dict(values or {})
    sets, removes, adds = [], [], []
    for index, (field, value) in enumerate((fields or {}).items()):
        expr_names[f"#f{index}"] = field
        if value is None:
            removes.append(f"#f{index}")
        else:
            expr_values[f":f{index}"] = to_ddb(value)
            sets.append(f"#f{index} = :f{index}")
    for index, (field, amount) in enumerate((add or {}).items()):
        expr_names[f"#a{index}"] = field
        expr_values[f":a{index}"] = amount
        adds.append(f"#a{index} :a{index}")

    clauses = []
    if sets:
        clauses.append("SET " + ", ".join(sets))
    if removes:
        clauses.append("REMOVE " + ", ".join(removes))
    if adds:
        clauses.append("ADD " + ", ".join(adds))
    if not clauses:
        return get_item(table, key)

    params: dict = {
        "Key": key,
        "UpdateExpression": " ".join(clauses),
        "ConditionExpression": "attribute_exists(#pk)" + (f" AND ({condition})" if condition else ""),
        "ExpressionAttributeNames": expr_names,
        "ReturnValues": "ALL_NEW",
    }
    if expr_values:
        params["ExpressionAttributeValues"] = expr_values
    try:
        return from_ddb(table.update_item(**params)["Attributes"])
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return None
        raise


def batch_delete(table, keys: Iterable[dict]) -> int:
    """Delete many items by primary key (``BatchWriteItem``, 25 at a time)."""
    count = 0
    with table.batch_writer() as batch:
        for key in keys:
            batch.delete_item(Key=key)
            count += 1
    return count
