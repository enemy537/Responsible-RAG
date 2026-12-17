# Responsible RAG

A retrieval-augmented chatbot for Canadian academic content on responsible AI. It answers from a curated knowledge base, adapts to the reader's profile, and cites its sources. It runs locally (Docker, local models) and, as planned, on AWS (serverless, us-east-2).

## Folder map

| Path | What it holds |
|---|---|
| `backend/` | FastAPI app, one Python package (`src/responsible_rag/`: `api`, `rag`, `ingest`, `adapters`, `data`), tests, Dockerfile |
| `frontend/` | Vite + React UI |
| `cloud/` | Terraform for AWS (skeleton) |
| `local/` | Docker Compose for the local deploy |
| `scripts/` | Dev and admin scripts; `migrate/` and `eval/` for migration and evaluation |
| `docs/architecture/` | The architecture spec and diagram |
| `docs/runbooks/` | Operational runbooks |
| `work/` | Agent work board: task specs and status |

## Run

```bash
make test        # backend unit tests (cd backend && uv run pytest)
make lint        # ruff
make local-up    # docker compose -f local/docker-compose.yml up --build -d
make local-down
```

Copy `example.env` to `.env` at the repo root before `make local-up`. Data lives outside the repo, in `../storage`.

## Docs

- [Architecture spec](docs/architecture/README.md)
- [Work board](work/README.md)
- [Runbooks](docs/runbooks/)
