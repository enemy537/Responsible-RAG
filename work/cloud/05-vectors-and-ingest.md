Status: done

# C5 — S3 Vectors, SQS, ingest Lambda, Transcribe, SES

**Spec:** §2.1 (Vector store, Ingestion, Transcription, Email), §4.4.
**Owns:** `cloud/modules/vectors/`, `cloud/modules/ingest/`, `cloud/modules/mail/`.
**Depends on:** C1, C4 (layers)

## Acceptance criteria
- [x] S3 vector bucket with indexes `kb` and `profiles` (1024 dims, cosine). Non-filterable metadata key `chunk_text`.
- [x] SQS ingest queue, visibility timeout of 16 min, DLQ after 3 receives, and an alarm on DLQ depth.
- [x] Ingest Lambda: zip, arm64, layers `deps-core` and `deps-ingest`, 2048 MB, 15 min, 2 GB ephemeral storage, SQS batch size 1, max concurrency 2.
- [x] Transcribe permissions: read the uploads bucket, write transcripts to the `transcripts/` prefix. That prefix triggers re-enqueue (S3 → SQS notification).
- [x] SES domain identity with DKIM records in Route 53. The production-access request is documented as a manual step.

## Notes
- **S3 Vectors:** the AWS provider `~> 6.0` supports `aws_s3vectors_vector_bucket` and `aws_s3vectors_index`, so no CLI fallback. Validated with Docker terraform 1.10 (fmt, init -backend=false, validate; the root passes with only a deprecation warning from C3's `hash_key`). Bucket `<prefix>-vectors`, SSE AES256, float32, 1024, cosine, `chunk_text` non-filterable.
- **Wiring:** `vectors` and `mail` are enabled in `cloud/main.tf` (mail uses `module.dns.zone_id`). `ingest` is a commented block, fully wired, to enable once `module.layers` and `module.observability` are on. It needs `backend/dist/ingest.zip` (B4/C7). Root outputs `vectors_bucket` and `ses_from_address` added; ingest outputs are a TODO comment in `outputs.tf`.
- **C6:** the DLQ depth alarm lives in the ingest module (`alarm_topic_arn` = `module.observability.alerts_topic_arn`); C6 should not duplicate it. The ingest log group (14 days) is also created in the module.
- **C3:** the ingest module owns the single `aws_s3_bucket_notification` on the uploads bucket (prefix `transcripts/`, suffix `.json`); C3 must not add another.
- **C4:** needs `module.vectors.index_arns` (query/get), `module.ingest.queue_arn` (SendMessage), `module.mail.identity_arn` (SES send) for the API role.
- **IAM:** Transcribe runs under the Lambda role (no DataAccessRole), so the role holds `s3:GetObject`/`DeleteObject` on the uploads bucket and `PutObject` on `transcripts/*`. B3 must write the transcript job output to `transcripts/<source_id>.json` in the uploads bucket.
- **Env vars set:** `APP_ENV`, `BLOB__BUCKET`, `QUEUE__QUEUE_URL`, `VECTORS__S3VECTORS_BUCKET`, `DYNAMODB__TABLE_PREFIX` (`<prefix>-`), `EMBEDDINGS__MODEL`.
- **Manual step (runbook, C7):** request SES production access (console, about 1 day) and wait for DKIM to verify after the NS records are at the registrar. SES MAIL FROM skipped.
