Status: done

# M2 — One-off Mongo → DynamoDB migration

**Spec:** §6, §7.
**Owns:** `scripts/migrate/mongo_to_dynamodb.py`, `backend/tests/test_m2_mongo_migration.py`.
**Depends on:** D1

## Acceptance criteria
- [x] Reads a Mongo dump or the live `../storage/mongo` and writes to DynamoDB (local or AWS through `--endpoint`).
- [x] Assigns `user_id` UUIDs, rewrites every `user_id = email` reference, and inlines profile and consent on the user.
- [x] Message order is preserved (`created_at#message_id`). Counts are verified per collection. `--dry-run` is supported.

## Notes

**Run** (from `backend/`; pymongo is a script-only requirement, imported lazily, the app no longer needs it):
`uv run --with pymongo python ../scripts/migrate/mongo_to_dynamodb.py --mongo-uri <uri> --mongo-db responsible_rag [--endpoint http://localhost:8000 --bootstrap] [--dry-run] [--table-prefix P] [--region R]`. Omit `--endpoint` for AWS (default credential chain). `--bootstrap` creates missing tables from `data/schema.py` (DynamoDB Local only; Terraform owns AWS tables).

**Behaviour.** `user_id` = uuid5(email), so re-runs are stable; profile and consent inlined on the user; ids of conversations, messages, feedback and alerts are ULIDs derived from the Mongo ObjectId (+ `created_at`), so re-runs overwrite (idempotent `PutItem`) and message order is kept (`sort_key = created_at#message_id`, ties broken by ObjectId). Conversations owned by `admin` (env login) keep `user_id=admin`; other conversations/messages with no matching user/conversation are dropped and counted; feedback keeps its row but loses a dangling `user_id`. Feedback `conversation_id`/`message_id` are remapped. No `ttl` is set on migrated items (they were persisted in Mongo). After writing, every expected key is read back per table (exit 1 on mismatch). 7 tests (moto; also run on DynamoDB Local with `TEST_DYNAMODB_ENDPOINT`).

**Real run** (throwaway `mongo:7` on a copy of `../storage/mongo/data`, no auth needed on the copy; `amazon/dynamodb-local`; both removed, copy deleted; original never mounted or written). Colima only shares `/Users`, so the copy lived under the home dir, not `/tmp`. Mongo counts: users 1, profiles 1, consent 1, conversations 2, messages 6, feedback 0, admin_alerts 0. DynamoDB after the run (and after a second identical run, no duplicates): users 1 (profile and consent inlined), conversations 2 (one `admin`), messages 6, other tables 0. Verify: all OK. No Mongo credentials were needed (none in `.env`).

**Dependencies.** None to add. `pymongo` removal from `backend/pyproject.toml` is fine for the app; run the script with `uv run --with pymongo`.

**Other agents' state.** At the end of my run `make lint` fails only in other tasks' files (import sorting in `api/routes/auth.py`, `data/{alerts,conversations,users}.py`) and `make test` has auth test setup errors from in-progress D2 work; my files are lint-clean and my tests pass.
