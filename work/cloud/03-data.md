Status: done

# C3 — DynamoDB tables, S3 buckets (uploads, archive), archiver

**Spec:** §6, §2.1.
**Owns:** `cloud/modules/data/`, `cloud/modules/archive/`.
**Depends on:** C1 (table definitions mirror D1 `data/schema.py`)

## Acceptance criteria
- [x] All D1 tables are on-demand, with TTL enabled where used. PITR is on for `users`, `conversations`, `messages` and `feedback`. A stream (NEW_AND_OLD_IMAGES) is on for `conversations` only. Every turn updates the conversation item, and message items carry no `user_id`, so a messages stream would add invocations with nothing for the archiver to do.
- [x] Uploads bucket is **transient**:
  - private
  - CORS for the site origin (`PUT`, exposing the `ETag` header for multipart)
  - lifecycle that aborts incomplete multipart uploads after 1 day and expires any object after 2 days (a safety net; ingestion deletes on success)
- [x] Archive bucket: versioned, noncurrent versions expire after 30 days, Glacier IR after 90 days, block public access.
- [x] Archiver Lambda (zip + `deps-core` layer) with the stream event source mapping, partial batch responses, and a least-privilege role.

## Notes
- D1 `schema.py` did not exist at the time of writing. Messages sort key is `sk` (`<created_at>#<message_id>`), rate_limits PK is `pk`. **Align with D1 if it differs.** GSI/LSI are named after their attribute (`email`, `updated_at`, `conversation_id`), all projection ALL.
- `module "data"` is wired in `cloud/main.tf` (inputs: `name_prefix`, `site_origins`; origins derived from `var.domain_name` plus `http://localhost:5173`). Root outputs added: `table_names`, `uploads_bucket`.
- `module "archive"` is **left commented** in `main.tf` (needs C4's `module.layers.deps_core_layer_arn`; the output name is an assumption) and the zip path `backend/dist/archiver.zip`. Uncomment once C4 lands.
- Data module outputs: `table_names`/`table_arns` (maps keyed users, conversations, messages, sources, feedback, alerts, rate_limits), `conversations_stream_arn`, `uploads_bucket`, `uploads_bucket_arn`. Archive outputs: `bucket`, `bucket_arn`, `function_name`.
- Table names: `<prefix>-users` ... `<prefix>-rate-limits`. Buckets: `<prefix>-uploads`, `<prefix>-archive`. Archiver env: `ARCHIVE_BUCKET`, `CONVERSATIONS_TABLE`, `MESSAGES_TABLE`. Handler needs GetItem/Query on both tables.
- The single event source mapping (conversations stream) filters: INSERT/MODIFY only without `ttl` in NewImage, plus all REMOVE.
- Validated modules standalone (terraform 1.10 fmt/init/validate). Root validate currently fails only because outputs.tf references `module.dns` from C2 (not yet wired).
- Uploads bucket IAM for the API/ingest roles belongs to C4/C5 (use `uploads_bucket_arn`).
