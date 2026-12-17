Status: done

# F0 — Restructure the repository (single agent, runs alone)

**Goal:** Move to the target layout in spec §10 with no behaviour change, and fix the memory import bug.
**Spec:** §10, §4.2 (memory bug).
**Owns:** the whole repo (exclusive; nothing else runs in parallel).
**Depends on:** —

## Acceptance criteria
- [x] `backend/src/responsible_rag/{api,rag,ingest,adapters,data}` exist. Code is moved with `git mv` (history kept) and imports are updated.
- [x] `/tests` moves to `backend/tests`, and `pyproject.toml` and `uv.lock` move to `backend/`.
- [x] Memory: `core/memory.py` (live) and the `core/memory/` package are merged into one `rag/memory.py`. `from …rag.memory import roll_window` works.
- [x] Deleted: `embedding/`, `docker/`, `Caddyfile`, `docker-compose.prod.yml`, `.github/` (all workflows — no CI/CD), `docs/deployment.md`, and the debug scripts listed in §10.
- [x] Created as empty skeletons with a `README.md` each: `cloud/`, `local/`, `scripts/migrate/`, `scripts/eval/`, `docs/runbooks/`. There is a root `Makefile` with `test` and `lint` targets.
- [x] `make test` passes (the same test count as before minus the deleted ones), and `ruff` is clean.
- [x] The root `README.md` is rewritten to be short: what it is, layout map, links to the docs and runbooks.

## Notes
**Tests.** Baseline (repo root, `uv run pytest`): 153 passed, 14 skipped, 2 failed, 19 errors, 5 collection errors (all `src.core.memory` import / `module 'src' has no attribute 'api'`). Final (`make test`): 232 passed, 14 skipped, 0 failed. No tests were deleted. `make lint` is clean (ruff fixed 46 import-order/unused-import issues caused by the renames).

**Module map** (under `backend/src/`, new root `responsible_rag/`):
- `api/**` -> `responsible_rag/api/**` (db/ stays inside api for now)
- `core/config.py` -> `config.py`
- `core/chat_guide.py` -> `rag/router.py` (not split into prompts; prompts remain inside it)
- `core/rag_chain.py` -> `rag/chain.py`; `core/retrievers.py` -> `rag/retrieval.py`
- `core/{reranker,memory,profiles,profile_prompt}.py` -> `rag/` (same names)
- `core/loaders/`, `chunker`, `transcriber`, `youtube`, `cloudflare` -> `ingest/`
- `core/{embeddings,vector_store}.py` -> `adapters/`
- `core/memory/` package (MemoryService, unused ConversationSummaryBufferMemory wrapper): deleted; `rag/memory.py` is the former live `core/memory.py`.
- `tests/`, `pyproject.toml`, `uv.lock` -> `backend/`
- `docker-compose.yml` -> `local/docker-compose.yml`; `docker/mongo-*` -> `local/mongo/` (compose still mounts them; remove with Mongo)
- `scripts/eval_chat_guide.py` -> `scripts/eval/`
- Root `.dockerignore` -> replaced by `backend/.dockerignore`.

**Surprises for later tasks**
- Backend docker build context is now `backend/` (Dockerfile COPYs `app.py`, `src/`, `pyproject.toml`, `uv.lock`). Not built here (containers not started); `docker compose config` passes. The image's editable install uses `mkdir -p src/responsible_rag`; verify with a real build.
- Tests no longer use `sys.path` hacks: `pythonpath = ["src"]` in `backend/pyproject.toml`; hatch wheel package is `src/responsible_rag`.
- Compose reads `../.env` (repo root `.env`); `example.env` still at root (L1 moves it to `local/.env.example`). Storage mounts are `../../storage/...` from `local/`, resolving to the same absolute `UofC/storage`.
- Settings defaults `../storage/resources` and `.env` are cwd-relative (unchanged); in the container cwd is `/app`. Run uvicorn from `backend/`.
- Scripts under `scripts/*.py` still import app modules via a `sys.path` hack pointing to `backend/src`; they were only import-renamed, not run. `backup.sh`, `mongo-backup.sh`, `qdrant-backup.sh`, `docker-tests.sh` are untouched apart from path fixes (the spec says the backup scripts go later).
- `make lint` covers `backend/` only. `data/` is an empty package with a README. Dependency list is unchanged (still has deepseek, pytubefix, yt-dlp, pymongo); `uv.lock` was not regenerated beyond uv's own sync.
- Stale root `.venv` is ignored by git; a new `backend/.venv` is now used.
