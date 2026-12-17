Status: review

# D1 — DynamoDB repositories (one implementation, local + AWS)

**Goal:** Replace Mongo and the in-memory ephemeral store with DynamoDB repositories that work against DynamoDB Local and AWS.
**Spec:** §6.
**Owns:** `backend/src/responsible_rag/data/`, `api/db/` (delete when done), `api/services/*` (repository wiring, **and the `SourceService` catalogue: list, get, update and status now read and write the `sources` table instead of scrolling vectors**), `api/routes/admin/sources.py` (catalogue CRUD endpoints only; B3 owns upload endpoints), `api/deps.py` (DB wiring only), `local/mongo/` (delete), related tests.
**Depends on:** F1

## Acceptance criteria
- [x] Tables `users`, `conversations`, `messages`, `sources`, `feedback`, `alerts`, `rate_limits` are defined in one place (`data/schema.py`). That module is used by a local bootstrap and mirrored by Terraform C3.
- [x] Every access pattern listed in the data survey is covered. The admin user search and stats use Scan with projection (no counters). Messages are paged by cursor (`LastEvaluatedKey`) instead of skip/limit, and the API contract change is noted for FE1.
- [x] `user_id` is a UUID, with a GSI on `email` for login. The JWT `sub` becomes `user_id`.
- [x] No chat-history consent → items get a `ttl` of +1 h. The in-process `InMemory*` repositories are deleted.
- [x] Cascade deletes (conversation, user, erasure) use `BatchWriteItem` and cover **feedback** too, which the current code misses.
- [x] `pymongo` is removed from the dependencies. Tests run on moto (no AWS needed); `TEST_DYNAMODB_ENDPOINT=http://127.0.0.1:8000 pytest` runs the same suite on DynamoDB Local.

## Notes

**Result.** `make test`: 290 passed, 6 skipped, 1 xfailed; `make lint` clean. The 40 new D1 tests (`test_d1_dynamodb_repositories.py`, `test_d1_chat_history_consent.py`) also pass on DynamoDB Local (`amazon/dynamodb-local`, run by me on port 8765, stopped). Fixture: `tests/dynamo_support.py` (`ddb`, loaded through new `tests/conftest.py`).

**Layout** (`backend/src/responsible_rag/data/`): `schema.py` (table/GSI/LSI/ttl definitions, `bootstrap_tables()`, header comment is a table of keys for C3), `client.py` (cached boto3 resource; `endpoint_url` set means DynamoDB Local with dummy creds), `_ddb.py` (cursor, ttl filter, update/batch helpers), `users.py` (`UserRepository`, `ProfileRepository`, `ConsentRepository`: profile and consent are maps on the user item), `conversations.py` (`ConversationRepository`, `MessageRepository`), `sources.py`, `feedback.py`, `alerts.py`, `rate_limits.py`, `erasure.py` (`erase_user_data`, used by admin delete and `DELETE /profile/data`), `ids.py` (ULID, UUID). `api/db/` and `api/.../memory_repositories.py` are deleted. `api/__init__.py` lifespan calls `bootstrap_tables()` only when `dynamodb.endpoint_url` is set.

**For B3: `SourceCatalog`** (`responsible_rag.data.sources`; implemented by `SourceRepository(get_table(schema.SOURCES))`, or `deps.get_source_repository()`):
```python
create(meta: dict) -> dict                    # source_id generated if absent; defaults kb="rag", status="processing", chunk_count=0
get(source_id) -> dict | None
set_status(source_id, status, *, error_message="", chunk_count=None) -> None   # status: uploading|processing|transcribing|indexed|error; "indexed" stamps ingested_at
set_reference(source_id, **reference) -> None  # original_filename, url, sha256, size_bytes, content_type, ingested_at; None values skipped; unknown key raises ValueError
```
Extras on `SourceRepository`: `update(source_id, fields)` (None value removes the attribute), `list_all(kb=None)`, `find_by_sha256(sha)` (Scan, duplicate-upload check), `delete(source_id)`. `SourceService` now needs `catalog=` (`SourceService(catalog=...)`, wired in `deps.get_source_service`). In the catalogue part I changed: list/get/create/update/delete/stats, `create_placeholder`, `clear_pending`, `fail_source`, `finalize_source` (these read/write the catalogue; vectors still go through `self.kb`). `placeholder` vectors are gone. B3 owns the rest of ingestion. Open point for B2/B3: `update_source` no longer rewrites vector payloads, so citation metadata stored on vectors can go stale after an admin edit.

**For FE1: API contract changes** (all under `/api/v1`):
- `GET /chat/conversations?limit=20&cursor=` returns `{conversations: [...], next_cursor: string|null, limit}`. `page` and `total` are gone. Pass `next_cursor` back as `cursor`; `null` means last page. Order is most recently updated first. A bad cursor is a 400.
- `GET /chat/conversations/{id}/messages?limit=50&cursor=` returns `{messages: [...], next_cursor}` (was a bare array). Oldest first.
- `GET /chat/conversations/{id}` returns the first 50 messages plus `next_cursor` (use it with the messages endpoint).
- `GET /admin/users/{id}/conversations?limit=&cursor=` returns `{conversations, next_cursor, limit}` (no `page`/`total`); `message_count` is the stored counter.
- Ids: `user_id` is a UUID; conversation ids are ULIDs; message ids are ULIDs. The JWT `sub` is the `user_id` (no longer the email) for registered users, and `/auth/me` returns `id` = `user_id`. Admin env login still has `sub="admin"` until D2 replaces it. Expect HTTP 404 for ids the user does not own.
- `GET /admin/users/*` list items and `/auth/me` no longer include `profile`/`consent` maps (flags `has_profile`, `has_consent` remain).

**For D2 (touched your files with small edits).** `routes/auth.py`: import, `_user_token` (sub = `user_id`), Google callback (sub = `user_id`), onboarding (`update_by_id`, bool result), `/me` (`get_by_id`). `services/auth_service.py`: `serialize_user` only. `routes/profile.py`: repositories and erasure call. `routes/feedback.py`: now writes through `FeedbackRepository` (token still required, your bug). `routes/admin/{alerts,dashboard,users}.py`: imports and cursor param. `UserService.stats()` uses one projected Scan; `_enrich` no longer makes profile/consent queries (N+1 reduced to 2 queries per user for counts; use a Scan-side count if you want to remove those). `FeedbackRepository.list_recent(limit, cursor)` exists for the admin feedback list (offset cursor, sorts a full Scan). `AlertRepository.create(type=, title=, message=, severity=)` is the writer for ingest/DLQ/budget alerts. `RateLimitRepository.hit(user_id, window, window_seconds)` returns the new count (nobody calls it yet; the table is defined for the quota guardrail).

**Decisions and deviations.**
- Added a second feedback GSI `user_id_index` (spec lists only `conversation_id`): erasure must delete general feedback that has no conversation. C3 must mirror it. Rate-limit table PK attribute is named `limit_key`.
- DynamoDB expires items lazily, so reads filter `ttl > now` (conversations, messages) and erasure deletes expired items too. No-consent items get `ttl` = now + `ephemeral_history_ttl_seconds` (3600).
- `ChatService` takes `feedback=` and `ephemeral_ttl_seconds=`; `ChatTurn` carries `user_id`; `ConversationRepository.record_turn(user_id, conversation_id, ...)` (the key needs the user). `record_turn` never creates an item.
- Email uniqueness cannot be enforced by DynamoDB (register checks first; a race can create two users with one email). Admin user search and stats are Scans; `total_messages` is a COUNT Scan of `messages`.
- `GET /feedback` rating/message writes anonymous `user_id` as absent (index keys cannot be null).
- Removed Mongo-only tests: `test_conversation_ids.py`, `test_models.py`, the Mongo half of `test_dataset_integration.py` (Qdrant half kept for B2).

**Dependencies.** Remove `pymongo>=4.9.0` from `backend/pyproject.toml` (also drops `bson`). Nothing to add (`boto3`, `moto` installed). `backend/layers/split.py` still mentions pymongo (B4).

**Config.** Deleted `mongo_uri`, `mongo_db` and `ephemeral_history_max_conversations` from `config.py`. `local/.env.example` may still list `MONGO_*` in its LEGACY block (F1/L1 file; I did not touch it).

**For L1.** `local/mongo/` appears already gone (I did not find it; my delete was blocked by the permission classifier, so verify). Compose should drop the `mongo` service and add `dynamodb-local` with `DYNAMODB__ENDPOINT_URL=http://dynamodb-local:8000`; the API creates tables on startup via `bootstrap_tables()`. Run tests on it with `TEST_DYNAMODB_ENDPOINT=http://127.0.0.1:8000`.
