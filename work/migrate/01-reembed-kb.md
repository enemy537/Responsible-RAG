Status: done

# M1 — Re-embedding script: Qdrant KB → S3 Vectors (or Qdrant)

**Goal:** Move the existing knowledge base into the format of the target embedder and store, and backfill the `sources` catalogue.
**Spec:** §7.
**Owns:** `scripts/migrate/reembed_kb.py`, `scripts/migrate/README.md`, tests.
**Depends on:** B2 (adapters), D1 (`sources` table)

## Acceptance criteria
- [x] `--source qdrant --target {s3vectors|qdrant} --embedder {bedrock|ollama} --collections kb,profiles [--dry-run] [--resume]`.
- [x] Reads by scrolling Qdrant directly (works offline against `../storage/qdrant`). Skips placeholder points (blank text or zero vectors).
- [x] Vector key = `source_id` plus a chunk content hash, so the script is idempotent and re-runs do not duplicate. Writes in batches of 500. Retries with backoff.
- [x] Backfills the `sources` table from the payload metadata (one item per `source_id`, status `indexed`, chunk count).
- [x] Prints a summary: points read, skipped, written, tokens embedded, estimated cost. A post-check compares counts per source.

## Notes
**Result.** `scripts/migrate/reembed_kb.py`, `scripts/migrate/README.md`, `backend/tests/test_m1_reembed.py` (9 tests, fakes plus moto DynamoDB). `make test` 307 passed; `make lint` clean.

**Dry-run** (read-only, against a throwaway `qdrant/qdrant` holding a copy of `../storage/qdrant`; container and copy removed afterwards):
- `kb` (rag_kb_collection): read 6450, placeholders skipped 15, duplicates 1, would write 6434, 73 sources, ~1.21M tokens.
- `profiles` (rag_profiles_collection): read 7272, skipped 0, duplicates 372 (same source and text), would write 6900, 51 sources, ~1.15M tokens.
- Total ~2.37M tokens, estimated **$0.047** with Titan v2. Vectors are named (`""` dense plus `langchain-sparse`); the script reads the dense one.

**Deviations and findings.**
- Bind-mounting a copy of the storage under /tmp or the scratchpad showed an empty `collections/` in the container (Docker Desktop on this Mac). Workaround: `docker create`, `docker cp`, `docker start` (in README).
- Duplicate chunks inside a source collapse to one vector (key = source_id + text hash), so written counts are lower than read counts. `chunk_count` in `sources` counts unique chunks.
- Vector metadata keeps citation fields only (title, source_type, authors, publication_date, publisher, url, doi, language, domain, year) plus `source_id` and `chunk_index`; the rest goes to `sources`. `original_filename` comes from payload `filename` or the basename of `source` (the `bg_<hex>_` prefix stripped); `sha256`/`size_bytes` are unknown for old data.
- Import-order trap for others: importing `responsible_rag.data.sources` first raises a circular import with `responsible_rag.api`; import `responsible_rag.api` first (the script and test do).
- Post-check compares per-source chunk counts of the run with the catalogue; it does not list the target index (S3 Vectors `list_vectors` would be extra cost/time).
- `--target qdrant` refuses to run when the target host:port equals the source URL.

**Run the real migration** (needs AWS credentials, S3 Vectors indexes `kb-chunks`/`profiles-chunks` and DynamoDB tables from Terraform; serve a copy of the Qdrant data first, see README):
```
cd backend
APP_ENV=aws VECTORS__S3VECTORS_BUCKET=<bucket> DYNAMODB__TABLE_PREFIX=<prefix> \
  uv run python ../scripts/migrate/reembed_kb.py --target s3vectors --embedder bedrock \
  --collections kb,profiles --qdrant-url http://localhost:6333   # add --resume after an interruption
```
Not run against AWS (no Bedrock/S3 Vectors calls made).
