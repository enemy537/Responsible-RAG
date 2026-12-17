"""One-off migration: MongoDB (old stack) -> DynamoDB (local or AWS). Task M2.

Run from ``backend/`` so ``responsible_rag`` is importable::

    uv run --with pymongo python ../scripts/migrate/mongo_to_dynamodb.py \\
        --mongo-uri mongodb://localhost:27017 --endpoint http://localhost:8000 --bootstrap

``pymongo`` is a script-only requirement (it is no longer an app dependency); it is
imported lazily, so the transformation code works without it.

What it does
- ``users``: ``user_id`` becomes a UUID derived from the email (uuid5), so re-runs
  produce the same id. ``profiles`` and ``consent`` documents are inlined on the
  user item as the ``profile`` / ``consent`` maps.
- Every ``user_id = email`` reference (conversations, feedback, profiles, consent)
  is rewritten to the new UUID. Conversations of the env-admin login (``admin``)
  keep ``user_id = admin``; anything else without a matching user is dropped and
  counted.
- ``conversations`` / ``messages`` / ``feedback`` / ``admin_alerts`` get ULIDs
  derived from the Mongo ObjectId, so ids are stable across re-runs and keep their
  order. Messages use ``sort_key = created_at#message_id``.
- Writes are idempotent ``PutItem`` (same key, same item). After writing, every
  expected key is read back and counted per table.
- ``--dry-run`` reads and transforms only (no DynamoDB calls).
"""

import argparse
import sys
import uuid
from collections import Counter
from datetime import UTC, datetime

from responsible_rag.data import _ddb, schema
from responsible_rag.data.ids import _CROCKFORD

NAMESPACE = uuid.UUID("6f1c0a52-3c1e-4c52-9a43-2f3a5d7b1e90")
COLLECTIONS = ("users", "profiles", "consent", "conversations", "messages", "feedback", "admin_alerts")


# ── Id derivation (deterministic, so re-runs overwrite instead of duplicating) ─


def _oid_bytes(oid) -> bytes:
    return oid.binary


def _oid_ms(oid) -> int:
    return int.from_bytes(_oid_bytes(oid)[:4], "big") * 1000


def _ulid(ms: int, tail: bytes) -> str:
    value = (ms << 80) | int.from_bytes(tail[-10:].rjust(10, b"\0"), "big")
    chars = []
    for _ in range(26):
        chars.append(_CROCKFORD[value & 31])
        value >>= 5
    return "".join(reversed(chars))


def _iso_ms(text, fallback_ms: int) -> int:
    try:
        return int(datetime.fromisoformat(str(text)).astimezone(UTC).timestamp() * 1000)
    except ValueError:
        return fallback_ms


def user_uuid(email: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"user:{email}"))


def _doc_id(doc: dict, created_at=None) -> str:
    """ULID for a Mongo document: time from ``created_at`` (else the ObjectId), tail from the ObjectId."""
    oid = doc["_id"]
    ms = _iso_ms(created_at, _oid_ms(oid)) if created_at else _oid_ms(oid)
    return _ulid(ms, _oid_bytes(oid))


def _clean(doc: dict, *drop: str) -> dict:
    return {k: v for k, v in doc.items() if k not in ("_id", *drop) and v is not None}


# ── Transformation ────────────────────────────────────────────────────────────


def transform(data: dict[str, list[dict]], *, admin_user_id: str = "admin") -> dict:
    """Mongo documents -> ``{"items": {table: [item, ...]}, "skipped": Counter, "source": Counter}``."""
    skipped: Counter = Counter()
    source = Counter({name: len(data.get(name, [])) for name in COLLECTIONS})
    items: dict[str, list[dict]] = {t.name: [] for t in schema.TABLES}

    ids: dict[str, str] = {}  # email or str(ObjectId) -> user_id
    profiles = {d["user_id"]: d for d in data.get("profiles", []) if d.get("user_id")}
    consents = {d["user_id"]: d for d in data.get("consent", []) if d.get("user_id")}
    for user in data.get("users", []):
        email = user.get("email")
        if not email:
            skipped["users:no_email"] += 1
            continue
        user_id = user_uuid(email)
        ids[email] = ids[str(user["_id"])] = user_id
        item = {**_clean(user), "user_id": user_id}
        if email in profiles:
            item["profile"] = _clean(profiles[email], "user_id")
        if email in consents:
            item["consent"] = _clean(consents[email], "user_id")
        items["users"].append(item)
    for name, docs in (("profiles", profiles), ("consent", consents)):
        if dangling := sum(1 for key in docs if key not in ids):
            skipped[f"{name}:no_user"] = dangling

    def owner(value) -> str | None:
        if value in ids:
            return ids[value]
        return value if value == admin_user_id else None

    conversation_ids: dict[str, str] = {}
    for conv in data.get("conversations", []):
        user_id = owner(conv.get("user_id"))
        if user_id is None:
            skipped["conversations:no_user"] += 1
            continue
        conversation_id = _doc_id(conv, conv.get("created_at"))
        conversation_ids[str(conv["_id"])] = conversation_id
        items["conversations"].append(
            {**_clean(conv), "user_id": user_id, "conversation_id": conversation_id}
        )

    message_ids: dict[str, str] = {}
    for msg in data.get("messages", []):
        conversation_id = conversation_ids.get(str(msg.get("conversation_id")))
        if conversation_id is None:
            skipped["messages:no_conversation"] += 1
            continue
        created_at = msg.get("created_at") or datetime.fromtimestamp(_oid_ms(msg["_id"]) / 1000, UTC).isoformat()
        message_id = _doc_id(msg, created_at)
        message_ids[str(msg["_id"])] = message_id
        items["messages"].append(
            {
                **_clean(msg),
                "conversation_id": conversation_id,
                "message_id": message_id,
                "created_at": created_at,
                "sort_key": f"{created_at}#{message_id}",
            }
        )

    for fb in data.get("feedback", []):
        item = _clean(fb)
        item["feedback_id"] = _doc_id(fb, fb.get("created_at"))
        if fb.get("user_id") is not None:
            user_id = owner(fb["user_id"])
            if user_id is None:  # keep the feedback, drop the dangling identity
                skipped["feedback:user_dropped"] += 1
                item.pop("user_id")
            else:
                item["user_id"] = user_id
        if fb.get("conversation_id"):
            item["conversation_id"] = conversation_ids.get(str(fb["conversation_id"]), fb["conversation_id"])
        if fb.get("message_id"):
            item["message_id"] = message_ids.get(str(fb["message_id"]), fb["message_id"])
        items["feedback"].append(item)

    for alert in data.get("admin_alerts", []):
        items["alerts"].append({**_clean(alert), "alert_id": _doc_id(alert, alert.get("timestamp"))})

    return {"items": items, "skipped": skipped, "source": source}


# ── Mongo (read) and DynamoDB (write, verify) ─────────────────────────────────


def read_mongo(uri: str, db_name: str) -> dict[str, list[dict]]:
    import pymongo  # script-only dependency

    db = pymongo.MongoClient(uri, serverSelectionTimeoutMS=10000)[db_name]
    return {name: list(db[name].find().sort("_id", 1)) for name in COLLECTIONS}


def connect(endpoint: str | None, region: str):
    import boto3

    kwargs = {"region_name": region}
    if endpoint:
        kwargs |= {"endpoint_url": endpoint, "aws_access_key_id": "local", "aws_secret_access_key": "local"}
    return boto3.resource("dynamodb", **kwargs)


def bootstrap(resource, prefix: str) -> list[str]:
    existing = {t.name for t in resource.tables.all()}
    created = []
    for table in schema.TABLES:
        name = schema.physical_name(table, prefix)
        if name not in existing:
            resource.create_table(**schema.create_table_args(table, prefix)).wait_until_exists()
            created.append(name)
    return created


def _key(table: schema.Table, item: dict) -> dict:
    return {k: item[k] for k in (table.hash_key, table.range_key) if k}


def write(resource, prefix: str, items: dict[str, list[dict]]) -> None:
    for table in schema.TABLES:
        target = resource.Table(schema.physical_name(table, prefix))
        with target.batch_writer(overwrite_by_pkeys=[k for k in (table.hash_key, table.range_key) if k]) as batch:
            for item in items[table.name]:
                batch.put_item(Item=_ddb.to_ddb(item))


def verify(resource, prefix: str, items: dict[str, list[dict]]) -> dict[str, tuple[int, int]]:
    """``{table: (expected, found)}``: every expected key is read back."""
    result = {}
    for table in schema.TABLES:
        name = schema.physical_name(table, prefix)
        keys = [_key(table, item) for item in items[table.name]]
        found = 0
        for start in range(0, len(keys), 100):
            pending = {name: {"Keys": keys[start : start + 100]}}
            while pending:
                response = resource.batch_get_item(RequestItems=pending)
                found += len(response["Responses"].get(name, []))
                pending = response.get("UnprocessedKeys") or {}
        result[table.name] = (len(keys), found)
    return result


def summary(plan: dict) -> list[str]:
    items, source = plan["items"], plan["source"]
    lines = [f"source  {name:14} {source[name]}" for name in COLLECTIONS]
    lines += [f"target  {name:14} {len(rows)}" for name, rows in items.items()]
    inlined = {a: sum(1 for u in items["users"] if a in u) for a in ("profile", "consent")}
    lines.append(f"inlined on users: {inlined}")
    lines += [f"skipped {reason}: {n}" for reason, n in sorted(plan["skipped"].items())]
    return lines


def main(argv: list[str] | None = None) -> int:
    from responsible_rag.config import get_settings

    cfg = get_settings().dynamodb
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--mongo-uri", default="mongodb://localhost:27017")
    parser.add_argument("--mongo-db", default="responsible_rag")
    parser.add_argument("--endpoint", default="", help="DynamoDB Local URL; omit to target AWS")
    parser.add_argument("--region", default=cfg.region)
    parser.add_argument("--table-prefix", default=cfg.table_prefix)
    parser.add_argument("--admin-user-id", default="admin", help="user_id kept as-is (env admin login)")
    parser.add_argument("--bootstrap", action="store_true", help="create missing tables (DynamoDB Local only)")
    parser.add_argument("--dry-run", action="store_true", help="read and transform, write nothing")
    args = parser.parse_args(argv)

    plan = transform(read_mongo(args.mongo_uri, args.mongo_db), admin_user_id=args.admin_user_id)
    print("\n".join(summary(plan)))
    if args.dry_run:
        print("dry run: nothing written")
        return 0

    resource = connect(args.endpoint or None, args.region)
    if args.bootstrap:
        print("created tables:", bootstrap(resource, args.table_prefix) or "none")
    write(resource, args.table_prefix, plan["items"])
    counts = verify(resource, args.table_prefix, plan["items"])
    ok = all(expected == found for expected, found in counts.values())
    for name, (expected, found) in counts.items():
        print(f"verify  {name:14} expected={expected} found={found} {'OK' if expected == found else 'MISMATCH'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
