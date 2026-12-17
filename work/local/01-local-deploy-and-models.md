Status: review

# L1 — Local deploy with hardware-optimized local models

**Goal:** `make local-up` brings up the full app on local models: Metal on macOS, CUDA on NVIDIA, CPU fallback.
**Spec:** §3.
**Owns:** `local/`, `Makefile` (local targets), `frontend/Dockerfile`, `docs/runbooks/local.md`.
**Depends on:** F1

## Acceptance criteria
- [x] `local/docker-compose.yml`:
  - frontend: nginx with the SPA fallback and an `/api` proxy (body limit large enough for 10 MB parts)
  - backend
  - qdrant: `../storage/qdrant`
  - dynamodb-local: `../storage/dynamodb`, persistent
  - mailpit
  - a table bootstrap that runs on start (service `tables`, runs `python -m responsible_rag.data.bootstrap`: D1 must provide it)
- [x] `local/models.sh`:
  - detects macOS arm64, Linux + `nvidia-smi`, or CPU, and the available memory
  - macOS: checks and starts native `ollama`, `llama-server` (reranker) and `whisper-server` (whisper.cpp) from brew, with Metal
  - NVIDIA: enables the `nvidia` compose profile with GPU reservations for the same three
  - pulls `qwen3:8b`, plus `bge-large`, the bge-reranker-v2-m3 GGUF and whisper `large-v3-turbo`
  - prints a clear summary
- [x] Verify the Ollama tags and sizes on ollama.com/library and record them in Notes.
- [x] **Embedding parity check** (spec §3): a script compares Ollama `bge-large` with 200 stored Qdrant vectors. Mean cosine ≥ 0.99, or it stops and points to M1 for a local re-embed.
- [ ] On the M4 Pro (24 GB), a chat turn and a short audio ingestion complete end-to-end. Record the latencies in Notes. **Chat verified by the coordinator, 2026-12-16:** through the frontend proxy (`:3000/api/v1`): admin login, dashboard, sources (73 after `make local-catalog`), the admin turns API, and an on-topic turn: 6 chunks retrieved, 3 cited, 15.3 s total (route 1.1 s, retrieve 2.3 s, answer 11.9 s, qwen3:8b warm). An off-topic question is declined. **Audio ingestion is still unverified.**

## Notes
**Files.** `local/docker-compose.yml` (rewritten), `local/models.sh`, `local/README.md`, `frontend/Dockerfile` (nginx `client_max_body_size 12m`, `proxy_request_buffering off`), `Makefile` (`local-models`, `local-up`, `local-down`, `local-models-down`), `.gitignore` (`local/.models.env`, `local/.run/`), `scripts/eval/embedding_parity.py`, `docs/runbooks/local.md`. `local/mongo/` deleted.

**Ports settled.** Ollama 11434, llama.cpp reranker 8081, whisper.cpp 8082 (match the `config.py` defaults). DynamoDB Local is published on host 8001 (container 8000) because 8000 is the backend.

**Tags and sizes (ollama.com/library, 2026-12-16).** `qwen3:8b` 5.2 GB (digest 500a1f067a9f, 40K ctx), `qwen3:4b` 2.5 GB, `bge-large:latest` (335M, F16) 671 MB, 1024 dim. Reranker `gpustack/bge-reranker-v2-m3-GGUF` `bge-reranker-v2-m3-Q8_0.gguf` 636 MB. Whisper `ggerganov/whisper.cpp` `ggml-large-v3-turbo.bin` 1.62 GB (fp16; q8_0 is 874 MB, q5_0 574 MB if memory matters). All pulled; models dir is `~/.cache/responsible-rag/models` (outside the repo).

**Embedding parity (PASS).** `python3 -I scripts/eval/embedding_parity.py`: 200 points of `rag_kb_collection` (6450 points, dense vector is the unnamed `""` vector next to `langchain-sparse`), Ollama `bge-large` vs stored: mean cosine 0.99837, median 0.99999, min 0.95288, dim 1024. No re-embed needed. The low tail is probably long chunks truncated by Ollama's context; M1 may still re-embed.

**Latencies (M4 Pro, Metal, components measured separately).** qwen3:8b via Ollama `/v1/chat/completions`: cold load 10.7 s, warm 1.4 s for 55 tokens (about 50 tok/s); JSON router call with `think:false` 0.25 s warm. Embedding about 35 ms per chunk (200 chunks in 7 s incl. Qdrant read). Rerank via llama-server 3 docs 94 ms. whisper large-v3-turbo on a 4 s WAV 1.07 s. Container to host (`host.docker.internal:11434`) verified from a Docker container on colima.

**Not verified.** Full app end-to-end (backend image build and chat/ingestion) was not run: other agents are mid-change, and `responsible_rag.data.bootstrap` (table creation) does not exist yet. The `nvidia` and `cpu` profiles only pass `docker compose config` (manifests for the CUDA llama.cpp and whisper.cpp images exist; the whisper `entrypoint: whisper-server` binary name is assumed). The frontend image was not rebuilt. Nothing else is running except what the user starts.

**Requests for others.**
- D1: provide `responsible_rag.data.bootstrap` (idempotent create-tables against `DYNAMODB__ENDPOINT_URL`), or tell L1 the real module name; update the `tables` service command.
- B2: llama-server `/v1/rerank` returns raw logits (e.g. -4.0, -11.0), not 0..1. Apply a sigmoid before comparing with `rerank.min_score` (0.01). Request body `{model, query, documents}`, response `results[{index, relevance_score}]`.
- B3: whisper-server endpoint is `POST /inference` (multipart `file`, `response_format=json`), returns `{"text": ...}`. `--convert` (video, m4a) needs host `ffmpeg`, which is **not installed** here; `models.sh` omits `--convert` and warns in that case (WAV 16 kHz only). `brew install ffmpeg` to enable.
- Port 8000 on this machine is held by another project's `ifarm-backend-dev` container, so `make local-up` here needs that stopped.
- `local/.env.example`: nothing to change; compose sets the model URLs and `LLM_MODEL` itself from `local/.models.env`. Remove the LEGACY `MONGO_*` lines when D1 lands.

**Stop.** `make local-down` (containers), `make local-models-down` (native servers started by `models.sh`).
