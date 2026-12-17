# Work board — agent orchestration

The spec is [docs/architecture/README.md](../docs/architecture/README.md). Every task traces back to it.

## How it works
- **One folder per workstream, one file per task.** The file *is* the spec: goal, owned paths, dependencies, acceptance criteria.
- **Roles:** Opus plans and writes and reviews task files. Sonnet agents execute exactly one task each. Opus reviews the diff against the acceptance criteria before the status moves to `done`.
- **Ownership:** a task may only edit the paths listed under **Owns**. If it needs something outside them, it stops and writes the request under **Notes**. This keeps parallel agents from colliding.
- **Status** (the first line of every task file): `proposed` → `ready` → `in-progress` → `review` → `done` (or `blocked: <reason>`).
- **Principles:** YAGNI, clean code, small diffs, tests with every change, no speculative abstractions. Delete instead of deprecating.

## Rules for parallel agents (phase 1)
- **Shared files.** `config.py`, `api/deps.py`, `Makefile`, `local/.env.example` and `local/docker-compose.yml`:
  - edit only your own block or target, using small exact-match edits (never rewrite the whole file)
  - re-read the file just before each edit; if an edit fails because the text changed, re-read and retry
- **Legacy config fields.** Delete only the `# LEGACY — removed by <your task>` fields you own, once nothing references them.
- **Dependencies.** Do **not** edit `backend/pyproject.toml` or `uv.lock`. `boto3`, `mangum`, `httpx` and `moto` are already installed. List packages to add or remove under **Notes → Dependencies**; the coordinator applies them once.
- **Tests.** Add your tests in new files named after your task. `make test` and `make lint` must be green when you finish. If a failure is caused by another agent's in-progress work, note it instead of "fixing" their files.
- **Never** touch `../storage`, commit, push, or call AWS write APIs. Read-only AWS calls (`list-*`, `get-*`, `describe-*`) are allowed to verify facts.

## Phases
| Phase | Runs | Tasks |
|---|---|---|
| 0 — foundation | **sequential**, before anything else | `0-foundation/*` |
| 1 — build | **parallel** (disjoint ownership) | `backend/*`, `data/*`, `frontend/*`, `cloud/*`, `local/*`, `migrate/*` |
| 2 — verify | parallel | `qa/*` |
| 3 — ship | sequential | `cloud/07-*` |

## Index
| ID | Task | Depends on |
|---|---|---|
| F0 | [0-foundation/01-restructure-repo.md](0-foundation/01-restructure-repo.md) | — |
| F1 | [0-foundation/02-ports-and-config.md](0-foundation/02-ports-and-config.md) | F0 |
| B1 | [backend/01-llm-and-guardrails.md](backend/01-llm-and-guardrails.md) | F1 |
| B2 | [backend/02-retrieval-adapters.md](backend/02-retrieval-adapters.md) | F1 |
| B3 | [backend/03-ingestion-pipeline.md](backend/03-ingestion-pipeline.md) | F1 |
| B4 | [backend/04-lambda-packaging.md](backend/04-lambda-packaging.md) | F1 |
| D1 | [data/01-dynamodb-repositories.md](data/01-dynamodb-repositories.md) | F1 |
| D2 | [data/02-admin-and-research-data.md](data/02-admin-and-research-data.md) | D1 |
| D3 | [data/03-conversation-archive.md](data/03-conversation-archive.md) | D1 |
| FE1 | [frontend/01-upload-and-config.md](frontend/01-upload-and-config.md) | F1 |
| FE2 | [frontend/02-ui-polish.md](frontend/02-ui-polish.md) | FE1, FE3 |
| FE3 | [frontend/03-admin-turn-review.md](frontend/03-admin-turn-review.md) | D2 |
| C1–C7 | [cloud/](cloud/) | F1 (C7 after all) |
| L1 | [local/01-local-deploy-and-models.md](local/01-local-deploy-and-models.md) | F1 |
| M1 | [migrate/01-reembed-kb.md](migrate/01-reembed-kb.md) | B2, D1 |
| M2 | [migrate/02-mongo-to-dynamodb.md](migrate/02-mongo-to-dynamodb.md) | D1 |
| Q1 | [qa/01-tests-and-eval.md](qa/01-tests-and-eval.md) | phase 1 |
