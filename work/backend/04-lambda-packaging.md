Status: review

# B4 — Lambda packaging: zip + layers; local Dockerfile

**Goal:** Package `api`, `ingest` and `archiver` as arm64 zip functions with shared dependency layers, tuned for execution time. Keep one local Dockerfile.
**Spec:** §4.4.
**Owns:** `backend/layers/`, `backend/lambdas/api_handler.py`, `backend/Dockerfile`, `backend/.dockerignore`, `Makefile` (target `build-lambdas` only).
**Depends on:** F1

## Acceptance criteria
- [x] `backend/layers/{deps-core,deps-api,deps-ingest}.txt`, exported from `uv.lock`. `build.sh` builds the layers with `uv pip install --python-platform aarch64-manylinux2014 --python-version 3.13 --target`, strips tests and `__pycache__`, and names each layer zip by its content hash.
- [x] Function zips contain only the package code. The `api` function's handler is `lambdas/api_handler.handler = Mangum(app, lifespan="off")`, with `mangum` in `deps-api`. The FastAPI app and clients are built at import. A unit test invokes the handler with a sample HTTP API v2 event for `/api/v1/health`.
- [x] A size check fails the build if any function's code plus layers exceeds 200 MB unzipped.
- [~] Execution-time hygiene: settings and clients are created at import time and reused, heavy imports are lazy (`api` must not import ingestion loaders), and there is an import-time budget test.
- [~] **SnapStart experiment:** measure cold start with and without SnapStart (Python 3.13). Add `after_restore` hooks to refresh boto3 sessions and HTTP clients. Record the numbers and the decision in Notes.
- [x] `backend/Dockerfile` (local only): `python:3.13-slim` with uv, runs uvicorn, no models baked in. `docker run` serves `/api/v1/health`.

## Notes (B4)
**Status of criteria.** `[~]` = partly done, see below. `docker run` criterion: see "Dockerfile".

**Built** (`make build-lambdas` -> `backend/layers/build.sh`, outputs in gitignored `backend/dist/`):
- `layers/split.py` reads `uv export --frozen` (with `# via` annotations) on every build and splits by import usage: seeds per layer (core / api / ingest), transitive closure, packages needed by both api and ingest move to core, local-only packages (`EXCLUDE`) are dropped. A new top-level dependency not listed in `split.py` fails the build, so every dependency change forces a layer decision. `deps-*.txt` are generated and committed.
- Layers installed with `--only-binary :all:` and `--python-platform aarch64-manylinux_2_28`, **not** `manylinux2014` as the spec says: numpy 2.4 and others ship no manylinux2014 aarch64 wheels, and AL2023 (glibc 2.34) runs 2_28 wheels. `greenlet` is skipped (no cp313 aarch64 wheel; only SQLAlchemy asyncio needs it).
- Zips are content-hashed (`deps-core-<hash of requirements>.zip`, `<fn>-<hash of code>.zip`), reproducible (sorted, fixed mtimes). Tests dirs and `__pycache__` stripped; `.dist-info` kept.
- Size check: code + that function's layers, fails above 200 MB (`LIMIT_MB`).

**Sizes with the current dependency set (unzipped / zipped):** deps-core 162 MB / 49 MB, deps-api 21 / 6, deps-ingest 163 / 80, code ~0.4 MB. api = 183 MB (passes, tight), **ingest = 325 MB (fails; Lambda's hard limit is 250)**, archiver = 162 MB.
Largest items: pymupdf 78 MB, onnxruntime 47 MB (pulled by `pymupdf-layout` <- `pymupdf4llm`), numpy 50 MB incl. libs (rank-bm25, langchain-community, pymupdf-layout), botocore 27, zstandard 22 (langsmith), sqlalchemy 15 (langchain-classic/community), lxml 13, langchain-community 11.

**Dependencies (coordinator, edit pyproject/uv.lock):**
- Remove once their code is gone: `fastembed`, `qdrant-client`, `langchain-qdrant`, `pymongo`, `langchain-huggingface`, `huggingface-hub`, `langchain-deepseek`, `pytubefix`, `yt-dlp`, `ffmpeg-python`, `uvicorn` (move to a `local` group; Lambda does not need it). They are already excluded from layers.
- To get ingest under the limit: replace `pymupdf4llm` with plain `pymupdf` (drops onnxruntime, networkx, pymupdf-layout, tabulate: about 50 MB); drop `rank-bm25` if B2 removes BM25 (numpy 50 MB goes if langchain-community/experimental also go); drop `langchain-community`, `langchain-classic`, `langchain-experimental` (SemanticChunker) if the new chunker does not need them (sqlalchemy, aiohttp, numpy follow). Ingest should land near 150 MB.
- Needed in layers: `mangum` (deps-api), `boto3`. `python-dotenv` stays in core (config imports it).

**Import time (macOS arm64, Python 3.12/3.13, warm disk cache, not Lambda):**
- `import lambdas.api_handler` on the full current tree: about 1.36 s (`-X importtime`); dominated by `responsible_rag.api.routes` (1.15 s), within it `adapters.vector_store` -> `langchain_qdrant` 0.65 s, `api.services.source_service` 0.94 s cumulative.
- Floor of the layer libraries (fastapi, mangum, boto3, pydantic-settings, httpx, openai, pyjwt, langchain-core): about 430 ms; fastapi 180, openai 280, boto3 100 ms standalone.
- The api import currently pulls ingestion modules (`pymupdf`, `pymupdf4llm`, `bs4`, `lxml`, `responsible_rag.ingest`) via `api.services.source_service`. `tests/test_lambda_api_handler.py::test_api_does_not_import_ingestion_libraries` is **xfail** until B3/D2 make that import lazy; remove the xfail then. The 4 s import budget test and the HTTP API v2 `/api/v1/health` handler test pass.
- Lambda RIE and an on-Lambda timing were not run: the layers cannot import the current tree yet (it still needs qdrant, pymongo). Re-measure after the dependency removals: `make build-lambdas`, then run `public.ecr.aws/lambda/python:3.13` locally with `dist` layers unzipped under `/opt`.

**SnapStart (not measured on AWS, read-only AWS rule; decision deferred to C7):**
- `lambdas/api_handler.py` registers `_after_restore` through `snapshot_restore_py.register_after_restore`; locally the import fails and the hook is skipped. The hook calls an optional `reset_clients()` in `adapters.aws`, `adapters.embeddings`, `adapters.vector_store`, `rag.reranker` if present (B1/B2 owners: expose it when you cache a boto3 client or httpx client at module level; credentials and sockets do not survive a restore). Also do not generate secrets or seeds at import time.
- For C4: SnapStart works only on **published versions**. In Terraform: `publish = true` and `snap_start { apply_on = "PublishedVersions" }` on `aws_lambda_function.api` (dynamic block gated by `var.api_snapstart`, default `false`), an `aws_lambda_alias` (e.g. `live`) pointing at the new version, and the API Gateway integration must use the **alias ARN** (`invoke_arn` of the alias), otherwise `$LATEST` runs without SnapStart. Runtime `python3.13`, arm64; check the arm64 + region support in the console. Expect the snapshot cache and restore charges plus a longer deploy (the version is initialised at publish).
- Decision rule: enable only if p50 cold start drops enough to matter against the budget (the spec's $1 per month cap on cache + restore). Try on a deployed stage: fire 20 cold starts each way (`Init Duration` / `Restore Duration` in the REPORT log lines) and record them here.

**Dockerfile.** `backend/Dockerfile` is now `python:3.13-slim` + uv, `uv sync --frozen --no-dev`, uvicorn, no models, no ffmpeg. `Dockerfile.test` deleted; `scripts/docker-tests.sh` now installs pytest in the same image at run time. `.dockerignore` also excludes `dist/ layers/ lambdas/`. Build result: `docker build backend` succeeded (first build about 12 min on colima, 2.32 GB image because the lock still carries fastembed, qdrant, onnxruntime etc.; it shrinks as dependencies are removed). `docker run -p 18000:8000` returned `{"status":"ok","version":"0.1.0"}` from `/api/v1/health`. `scripts/docker-tests.sh` was syntax-checked only, not run.

## Dependency cleanup (DEPS agent)
**Result (unzipped, `make build-lambdas`):** deps-core 162 -> 78.8 MB, deps-api 21 -> 20.9, deps-ingest 163 -> 69.3. Functions: api 183 -> 100.3 MB, ingest 325 -> 148.7 MB (was FAIL), archiver 162 -> 79.4, alerts 79.4. All under 200 MB (Lambda hard limit 250). Layer zips: core 29 MB, api 6 MB, ingest 29 MB.
**Import time (macOS, warm cache, not Lambda):** `lambdas.api_handler` about 0.47 s (was 1.36 s); ingest worker + loaders + chunker about 0.33 s. No Lambda RIE measurement.

**Code changes**
- PDF: plain `pymupdf` `page.get_text("text")`; `strip_references` also matches plain-text headings (optionally numbered, case-insensitive) as well as markdown `#` headings.
- Text loader reads the file (utf-8, `errors="replace"`); web loader uses `httpx` (timeout 30, same headers, redirects) + BeautifulSoup `lxml`, dropping script/style/nav/footer.
- `ingest/chunker.py`: `SmartChunker` (semantic) replaced by `Chunker`, `RecursiveCharacterTextSplitter` with `fallback_chunk_size` / `chunk_overlap`. Removed settings `use_semantic_chunking`, `max_chunk_size` (config.py, `local/.env.example`).
- Deleted `adapters/vector_store.py` (KnowledgeBase), `tests/test_vector_store_search.py`, `scripts/build_profiles_kb.py`, `scripts/test_profile_*.py`. No port change was needed. `SourceService` lost its legacy ingestion half (ingest_*, finalize, placeholder; nothing called it) and now deletes vectors through `get_vector_store().delete_by_source` (index `profiles` or `kb` from the row's `kb`). The router summary reads `SourceRepository.list_all(kb="rag")`. `test_dataset_integration.py` lost the KnowledgeBase tests (upload-policy test now uses `LoaderRegistry`).
- `admin/uploads.py`: `LoaderRegistry` and `blob_key` (worker) imported inside functions. `ingest.catalog` stays a top-level import (stdlib only; tests override `get_catalog`), so the import probe now checks `ingest.loaders` / `ingest.worker` rather than the `ingest` package. xfail removed; test passes.
- New tests: `tests/test_dependency_cleanup.py` (references, PDF, text, web, chunker, source delete).

**Dependencies removed:** langchain, langchain-community, langchain-classic, langchain-experimental, langchain-huggingface, huggingface-hub, openai (unused), rank-bm25, pymupdf4llm, ffmpeg-python, pytubefix, yt-dlp, pymongo, langsmith, langchain-deepseek, langchain-qdrant, fastembed; also the unused `scripts` / `openvino` extras and the duplicate `dev` extra. `qdrant-client` and `uvicorn[standard]` moved to `[dependency-groups] local`; `dev` migrated from `tool.uv.dev-dependencies`; `default-groups = ["dev", "local"]` so `uv run` / `make test` have both. `pymongo` for `scripts/migrate/mongo_to_dynamodb.py` is still `uv run --with pymongo`.
**Build wiring:** `layers/build.sh` exports with `--no-default-groups` (so `local` never reaches a layer; step 5 tfvars output untouched); `backend/Dockerfile` runs `uv sync --frozen --no-default-groups --group local`. `layers/split.py` lost its `EXCLUDE` list and its seeds were trimmed to what is imported. `adapters/vectors/qdrant.py` imports `qdrant_client` at module level, but only the factory loads it when `VECTORS__PROVIDER=qdrant`, so the Lambda never does.
**Left:** `docker build backend` not re-run after the dependency changes; scripts/docker-tests.sh still starts Qdrant/Mongo containers for tests that no longer exist (not touched). The `_after_restore` hook no longer lists `adapters.vector_store`.
