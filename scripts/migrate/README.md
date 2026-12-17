# scripts/migrate/

One-off migration scripts. Run them from `backend/` so `responsible_rag` is importable.

- `reembed_kb.py`: Qdrant to Bedrock Titan v2 / S3 Vectors (or Ollama / Qdrant). Task [M1](../../work/migrate/01-reembed-kb.md).
- `mongo_to_dynamodb.py`: Mongo to DynamoDB. Task [M2](../../work/migrate/02-mongo-to-dynamodb.md).

## reembed_kb.py

Scrolls the source Qdrant collections (`rag_kb_collection` as `kb`, `rag_profiles_collection` as `profiles`), skips placeholders (blank text or zero vector), embeds `page_content` with the target embedder and upserts through the vector store port in batches of 500 (the `put_vectors` limit). It then backfills the `sources` table: one item per `source_id`, status `indexed`, `chunk_count` and the reference fields found in the payload. No raw files are stored.

- Vector key: `source_id-` plus the first 16 hex chars of SHA-256 of the chunk text. Re-runs overwrite, never duplicate; identical chunks inside one source collapse to one vector.
- Retries embed and put calls with exponential backoff (5 attempts).
- Checkpoint: `<checkpoint-dir>/reembed_<kb>.json` (default `/tmp/reembed-kb`) after each batch. `--resume` continues from it; without `--resume` the run starts from scratch.
- Summary: points read, skipped, duplicates, written, estimated tokens (chars/4) and cost (Titan v2 $0.02/M tokens). Real runs end with a post-check comparing chunk counts per source with the catalogue.
- The source Qdrant must be a running server (`--qdrant-url`). To read `../storage/qdrant` offline, serve a COPY of it with `qdrant/qdrant` (never mount the original). On Docker Desktop for Mac, bind mounts of copies under `/tmp` came up empty; `docker create` then `docker cp <copy>/. <container>:/qdrant/storage/` then `docker start` works.

```bash
cd backend
# 1. dry run: counts and cost estimate only, no AWS calls
uv run python ../scripts/migrate/reembed_kb.py --dry-run --qdrant-url http://localhost:6333

# 2. real run to AWS (needs AWS credentials, APP_ENV=aws and the S3 Vectors indexes created)
APP_ENV=aws VECTORS__S3VECTORS_BUCKET=<bucket> DYNAMODB__TABLE_PREFIX=<prefix> \
  uv run python ../scripts/migrate/reembed_kb.py --target s3vectors --embedder bedrock \
  --collections kb,profiles --qdrant-url http://localhost:6333

# resume after an interruption
... same command ... --resume

# local re-embed with Ollama into a different Qdrant (not the source server)
DYNAMODB__ENDPOINT_URL=http://127.0.0.1:8000 VECTORS__QDRANT_PORT=6334 \
  uv run python ../scripts/migrate/reembed_kb.py --target qdrant --embedder ollama
```
