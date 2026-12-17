# Local deploy runbook

Runs the full app on your machine with local models. Spec: [architecture §3](../architecture/README.md).

## Quick start

```bash
cp local/.env.example .env      # once; set AUTH__JWT_SECRET, AUTH__ADMIN_PASSWORD
brew install ollama llama.cpp whisper-cpp ffmpeg   # macOS, once (ffmpeg only for video / non-WAV audio)
make local-up
make local-catalog   # once, on a fresh DynamoDB: lists the existing Qdrant KB as sources
```

`make local-up` runs `local/models.sh up` (starts and provisions the model hosts, writes `local/.models.env`) and then `docker compose up --build -d`.

| URL | What |
|---|---|
| http://localhost:3000 | frontend (nginx, proxies `/api/v1/` to the backend) |
| http://localhost:8000/api/v1/health | backend |
| http://localhost:8025 | Mailpit inbox (verification and reset emails) |
| http://localhost:6333/dashboard | Qdrant |
| http://localhost:8001 | DynamoDB Local (`aws dynamodb list-tables --endpoint-url http://localhost:8001 --region us-east-2`) |

Ports 8000 and 3000 must be free (stop other stacks first).

Sign in to the admin at http://localhost:3000/admin with `AUTH__ADMIN_EMAIL` / `AUTH__ADMIN_PASSWORD` from `.env`. The account is created on the first admin login.

## Model hosts

`models.sh` picks the host by hardware.

| Hardware | Model host |
|---|---|
| macOS arm64 | native `ollama serve`, `llama-server --rerank`, `whisper-server` (Metal). The backend reaches them via `host.docker.internal`. |
| Linux + `nvidia-smi` | compose profile `nvidia`: `ollama/ollama`, `ghcr.io/ggml-org/llama.cpp:server-cuda`, `ghcr.io/ggml-org/whisper.cpp:main-cuda` with GPU reservations. Needs the NVIDIA container toolkit. |
| other | compose profile `cpu`, `qwen3:8b` (slow). |

LLM: `qwen3:8b` everywhere; it is the only supported local chat model (override by editing `LLM_MODEL` in `local/.models.env`, or per role with `LLM__ANSWER_MODEL` etc. in `.env`).

| Component | Port | Model | Size |
|---|---|---|---|
| Ollama (chat) | 11434 | `qwen3:8b` | 5.2 GB |
| Ollama (embeddings) | 11434 | `bge-large` (335M, F16, 1024 dim) | 671 MB |
| llama.cpp reranker | 8081 | `gpustack/bge-reranker-v2-m3-GGUF` Q8_0 | 636 MB |
| whisper.cpp | 8082 | `ggml-large-v3-turbo.bin` | 1.6 GB |

GGUF and whisper files are downloaded to `~/.cache/responsible-rag/models` (override with `MODELS_DIR`). Downloads resume if interrupted.

Ollama is started with `OLLAMA_HOST=0.0.0.0` (the Docker VM must reach it) and `OLLAMA_KEEP_ALIVE=30m`.

```bash
local/models.sh status      # which hosts answer
tail -f local/.run/*.log    # native server logs (macOS)
make local-models-down      # stop the native servers models.sh started (or the model containers)
make local-down             # stop the app containers
```

`local/models.sh down` stops only what the script started (pid files in `local/.run/`). An Ollama you started yourself or via `brew services` is left alone.

## Data

| Path (relative to the repo) | Contents | Notes |
|---|---|---|
| `../storage/qdrant` | existing knowledge base | mounted as-is, never modified by setup |
| `../storage/dynamodb` | DynamoDB Local database | created on first start |
| `../storage/uploads` | upload scratch area | raw files are deleted after ingestion; only a reference is kept |

The `tables` one-shot service creates the DynamoDB tables on every start (idempotent) before the backend starts.

## Checks

```bash
# Embedding parity: stored Qdrant vectors vs Ollama bge-large (needs qdrant + ollama running)
docker compose -f local/docker-compose.yml up -d qdrant
python3 -I scripts/eval/embedding_parity.py          # mean cosine must be >= 0.99
```

If the mean is below 0.99, re-embed the KB locally ([work/migrate/01-reembed-kb.md](../../work/migrate/01-reembed-kb.md)).

Validate the NVIDIA and CPU profiles without a GPU:
`COMPOSE_PROFILES=nvidia docker compose -f local/docker-compose.yml config -q`.

## Troubleshooting

- **Backend cannot reach models.** From the host, `local/models.sh status` must show all three up. `host.docker.internal` is provided by Docker Desktop and colima; on Linux compose adds it through `host-gateway`.
- **Port already allocated.** Another stack holds 8000, 3000, 6333 or 11434. Stop it or change the left side of the port mapping.
- **Video or m4a ingestion fails.** whisper-server runs with `--convert`, which needs `ffmpeg` on the host (`brew install ffmpeg`).
- **First chat is slow.** Ollama loads the model on first use; `OLLAMA_KEEP_ALIVE` keeps it for 30 minutes.
- **Reset DynamoDB data.** Stop the stack and delete `../storage/dynamodb`. Do not touch `../storage/qdrant`.
