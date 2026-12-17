Status: done

# D3 — Conversation replica on S3 (Archiver Lambda)

**Goal:** Keep an S3 replica of consented conversations for availability and research, with erasure that propagates.
**Spec:** §2.1 (Conversation replica), §6 (archive layout, erasure).
**Owns:** `backend/lambdas/archiver_handler.py`, `backend/src/responsible_rag/data/archive.py`, related tests.
**Depends on:** D1

## Acceptance criteria
- [x] On a stream INSERT or MODIFY for a conversation or message, rewrite `conversations/<user_id>/<conversation_id>.json` (conversation plus all messages). Items with `ttl` (ephemeral) are skipped.
- [x] On REMOVE, delete the object. Versioned bucket; noncurrent versions expire after 30 days.
- [x] The handler is idempotent and uses partial batch failure reporting. Tests use moto or DynamoDB Local events.
- [x] Locally the archive is optional (off by default), with no extra container.

## Notes
**Env vars the handler reads:** `ARCHIVE_BUCKET`, `CONVERSATIONS_TABLE`, `MESSAGES_TABLE` (physical names, including any prefix). Matches C3.
**IAM:** `dynamodb:GetItem` on conversations, `dynamodb:Query` on messages, `s3:PutObject` and `s3:DeleteObject` on `<archive>/conversations/*`, plus the stream actions on the stream ARNs (`dynamodb:GetRecords`, `GetShardIterator`, `DescribeStream`, `ListStreams`) and logs. Reads are consistent reads.
**Object schema:** `conversations/<user_id>/<conversation_id>.json` = `{"conversation": {<item as stored>}, "messages": [<items ordered by sort_key>]}`. Items are copied whole (no field whitelist), so D2's `trace` is included. Decimals become int or float. Messages with `ttl` are omitted.
**Behaviour:** one rebuild per conversation per batch, always from the live tables (replay and out-of-order safe). If the conversation is gone or has `ttl` at rebuild time, the object is deleted. REMOVE of a conversation deletes the object. Failure reports every `SequenceNumber` of the failed conversation in `batchItemFailures` (needs `ReportBatchItemFailures` on the mapping).
**Point for C3 / D1:** stored messages have no `user_id`, so a messages-stream record cannot be mapped to an S3 key; the handler skips those. Each turn also updates the conversation item (`record_turn`), which triggers the rebuild, so the messages-stream mapping is unnecessary. **Resolved:** the coordinator dropped the messages stream in Terraform; only the conversations stream feeds the archiver.
**Config:** `archive.enabled` (env `ARCHIVE__ENABLED`, default false) added to `config.py`; locally there is no stream and no container, so nothing runs. Nothing reads the flag yet.
**Dependencies:** none (boto3 only; the handler imports `responsible_rag.data.archive`, which must be in the layer or zip, with no pydantic imports on that path except none).
