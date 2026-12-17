Status: review

# B3 — Async ingestion: multipart uploads, job queue, ingest worker, transcription

**Goal:** Replace the in-process `ThreadPoolExecutor` and `BackgroundTasks` with `BlobStore` (multipart) + `JobQueue` + an idempotent worker that runs locally (thread) and in Lambda (SQS). Raw files are deleted after ingestion; only a reference is kept.
**Spec:** §1 decisions, §2.1 (Uploads, Ingestion, Transcription), §4.1, §6 (`sources`).
**Owns:** `ingest/`, `adapters/blob.py`, `adapters/queue.py`, `adapters/transcribe.py`, `api/routes/admin/sources.py` (upload and ingest endpoints only), `api/routes/documents.py`, `backend/lambdas/ingest_handler.py`, related tests.
**Depends on:** F1

## Acceptance criteria
- [x] Multipart upload API (admin only):
  - `POST /admin/sources/uploads` takes `{filename, size, content_type, sha256, metadata}` and returns `{source_id, upload_id, part_size, parts:[{n, url}]}`. Files ≤ 10 MB get a single part.
  - `POST /admin/sources/uploads/{source_id}/complete` takes `{parts:[{n, etag}]}`, then completes the upload and enqueues ingestion.
  - `DELETE …/uploads/{source_id}` aborts the upload.
  - The maximum size is configurable (default 2 GB).
- [x] `BlobStore` adapters:
  - S3 uses presigned `UploadPart` URLs, valid 1 h.
  - Local uses backend endpoints that write parts to `../storage/uploads/tmp` and concatenate them on complete. The frontend code path is identical.
- [x] URL sources (web pages): `POST /admin/sources/url` enqueues directly. There is no YouTube downloading anywhere; the admin uploads the media file and may set `url` as the reference.
- [x] Worker:
  - idempotent on `source_id`
  - status moves uploading → processing → (transcribing) → indexed | error, in the `sources` table
  - verifies the SHA-256 and rejects duplicates by hash, with a clear message
  - **deletes the raw file (and any transcript) after success or permanent failure**
  - stores the reference fields (§6)
- [x] `Transcriber`:
  - AWS: Amazon Transcribe async job on the S3 object (audio or video). The transcript S3 event re-enqueues stage 2.
  - Local: the whisper.cpp server (`/inference`, `--convert` for video).
- [x] No files persist on Lambda `/tmp` beyond one invocation. Loaders that need a file stream from S3 to `/tmp` and clean up.
- [x] YouTube download code (`youtube.py`, `routes/metadata.py`, `/admin/sources/youtube`) is deleted, and `pytubefix`, `yt-dlp` and `ffmpeg-python` are removed from the dependencies. Coordinate with FE1, which removes the UI.

## Notes

### Upload API for FE1 (all admin-only, base `/api/v1/admin/sources`)
**1. Start.** `POST /uploads`
```json
{"filename": "talk.mp4", "size": 734003200, "content_type": "video/mp4", "sha256": "<64 hex>",
 "metadata": {"title": "...", "kb": "kb", "authors": [], "publication_date": null, "publisher": null,
              "url": "https://youtube.com/...", "doi": null, "language": null, "description": null,
              "tags": [], "content_sensitivity": "low", "internal_notes": null}}
```
`metadata` is optional; `kb` is `"kb"` (default) or `"profiles"`; `url` is only a reference. Returns `201`:
```json
{"source_id": "uuid", "upload_id": "...", "part_size": 10485760,
 "parts": [{"n": 1, "url": "https://..."}, {"n": 2, "url": "..."}]}
```
Part `n` covers bytes `[(n-1)*part_size, min(n*part_size, size))`. Errors: `400` unsupported type / bad sha256, `409` duplicate SHA-256 (detail names the existing source), `413` over `cfg.blob.max_upload_bytes` (default 2 GB).

**2. Upload each part:** `PUT <url>` with the raw bytes as the body, **no `Authorization` header** (the URL is the capability; S3 rejects extra auth headers). Read the `ETag` response header (S3 needs CORS `ExposeHeaders: ETag`; the local endpoint returns it too). Local URLs are relative (`/api/v1/admin/sources/uploads/parts/{upload_id}/{n}`): resolve them against the API origin. Parts can go in parallel and be retried.

**3. Complete.** `POST /uploads/{source_id}/complete`
```json
{"parts": [{"n": 1, "etag": "\"abc\""}, {"n": 2, "etag": "\"def\""}]}
```
Returns `202 {"source_id": "...", "status": "processing"}`. Poll the catalogue endpoint `GET /admin/sources/{id}`; `status` goes `processing` -> (`transcribing`) -> `indexed` | `error` (`error_message` is set).

**4. Abort.** `DELETE /uploads/{source_id}` -> `{"status": "aborted", "source_id": "..."}`. Only while status is `uploading`.

**URL source (web page).** `POST /url` `{"url": "https://...", "metadata": {...same...}}` -> `202 {"source_id", "status": "processing"}`.

Removed endpoints: `POST /upload`, `/webpage`, `/youtube`, `GET /metadata`, `POST /documents/upload`. Supported suffixes: pdf, txt, md, rst, markdown, and media mp3 wav m4a flac ogg aac mp4 webm mov mkv.

### SourceCatalog contract for D1
`responsible_rag/ingest/catalog.py` defines `SourceCatalog` (Protocol) and `InMemoryCatalog` (tests). D1's `sources` repository must implement:
`get(source_id) -> dict | None`, `create(row: dict) -> None`, `find_by_sha256(sha256) -> dict | None`, `set_status(source_id, status, *, error_message="", chunk_count=None) -> None`, `set_reference(source_id, **fields) -> None` (merge attributes), `delete(source_id) -> None`.
Row keys written by B3: `source_id, kb, status, source_type, title, authors, publication_date, publisher, url, doi, language, description, tags, content_sensitivity, internal_notes, original_filename, sha256, size_bytes, content_type, upload_id, ingested_at, chunk_count, error_message`. Wiring: call `ingest.catalog.set_catalog(repo)` at startup (or D1 edits `get_catalog()` default). Until then the route/worker raise a clear error.

### Implementation
- `adapters/blob.py` (`S3BlobStore`, `LocalBlobStore`), `adapters/queue.py` (`SqsJobQueue`, `LocalJobQueue` + `JobPending`, 3 attempts), `adapters/transcribe.py` (`AwsTranscriber`, `WhisperCppTranscriber`; both add `delete(handle)`, which the worker calls via `getattr`, so the `Transcriber` port in `ports.py` is unchanged).
- Blob key is `uploads/{source_id}/{sanitised filename}`; Transcribe job name and transcript key are `rrag-{source_id}` and `transcripts/rrag-{source_id}.json`. Terraform (C-track) must add an S3 `ObjectCreated` notification on prefix `transcripts/` to the ingest queue, a 1-day abort-incomplete-multipart lifecycle rule, a lifecycle expiry on `transcripts/` as a safety net, and S3 CORS with `ExposeHeaders: ETag` and `AllowedMethods: PUT` for the admin origin. Lambda IAM: `s3:GetObject/DeleteObject/PutObject`, `transcribe:StartTranscriptionJob/GetTranscriptionJob/DeleteTranscriptionJob`.
- `ingest/worker.py`: `IngestWorker.process(job, final_attempt)`; stages `start` and `transcript`. Permanent failures (`IngestError`: sha mismatch, duplicate, empty text, failed transcription, missing file) set `error` and clean up immediately. Unexpected errors re-raise (SQS/local retry) until `final_attempt`, then the same failure path. Chunks are written with deterministic UUIDv5 ids after `delete_by_source`, so a re-run replaces. Vector metadata: citation fields + `source_id` + `chunk_index`. Local transcription is polled through the queue; on AWS the transcript S3 event drives stage 2 (the worker raises `JobPending`, which Lambda turns into a batch failure/retry only if the event arrives early).
- `lambdas/ingest_handler.py`: accepts SQS records holding either API jobs or S3 event notifications; returns `batchItemFailures`; `final_attempt` = `ApproximateReceiveCount >= 3`.
- Routes: new `api/routes/admin/uploads.py` (mounted from `sources.py` via `include_router`), schemas in `api/schemas/uploads.py`. In `sources.py` I removed only the thread pool, `/upload`, `/webpage`, `/youtube` and the pending-file branch of `PUT /{id}` (it is now a sync def). `routes/__init__.py`: removed the metadata and documents routers (small exact edit outside Owns, required by the deletions). `POST /documents/upload` is deleted (it let any user ingest; admins use the new API).
- Deleted: `ingest/youtube.py`, `ingest/cloudflare.py`, `ingest/transcriber.py`, `ingest/loaders/{youtube,audio}.py`, `routes/metadata.py`, `routes/documents.py`. `LoaderRegistry` now knows media suffixes (`audio`/`video` source types, 2 GB limit) but has no media loader.
- Local `PUT .../uploads/parts/{upload_id}/{n}` has no bearer auth: the random `upload_id` is the capability, as with a presigned URL.

### Dependencies (coordinator applies)
Drop: `ffmpeg-python`, `pytubefix`, `yt-dlp`. Nothing to add (`boto3`, `httpx`, `moto` present).

### Requests to other owners
- D1: implement `SourceCatalog` (above) and call `ingest.catalog.set_catalog(...)` at startup (API and Lambda). `SourceService` in `api/services/source_service.py` still contains the Qdrant-era `ingest_*` methods and `schemas/source.py` still has `YouTubeUploadRequest`/`URLUploadRequest`: delete them with the rewrite (they are now unreferenced by routes). `ingest_uploaded_file` still reads `settings.upload_dir`.
- B2: the worker calls `get_embedder()`, `get_vector_store()` and `SmartChunker(embedding_function=embedder)` (semantic chunker only needs `embed_documents/embed_query`).
- FE1: remove the YouTube UI and the `/metadata` call; use the API above.
- Mailer still has no owner.

### Result
`tests/test_b3_ingestion.py`: 32 passed (moto S3/SQS/Transcribe, mocked whisper.cpp HTTP, route flow, Lambda). `make lint` clean. Full `make test` has failures only in other agents' in-progress chat/conversation code (`ChatService feedback`, `ConversationRepository.ttl_seconds`). Not covered: a real S3 presigned PUT from a browser (moto does not intercept raw HTTP), and the real Transcribe JSON output beyond `results.transcripts[0].transcript`.
