# Responsible-RAG — Target Architecture (local + AWS)

> **Status:** PROPOSAL — for review. Nothing here is implemented yet.
> **Date:** 2026-12-16 · **Diagram:** [architecture.excalidraw](architecture.excalidraw) (open at excalidraw.com → *Open*)
> **Work board:** [/work](../../work/README.md), where agents pick up tasks once this document is approved.

## 1. Goals and constraints

| # | Requirement | Consequence |
|---|---|---|
| 1 | **Low cost is the top priority** | Everything is serverless and pay-per-request. No VPC, NAT gateway, RDS, OpenSearch or always-on container. Idle cost is about $2/month. |
| 2 | Cloud region **us-east-2 (Ohio)** | Every resource is in us-east-2 except reranking (us-west-2, see §4.3) and the CloudFront certificate (us-east-1, an AWS rule). |
| 3 | Two deploys, **one codebase** | The same backend image runs in docker locally and in Lambda. Config picks the adapters (`APP_ENV=local` or `aws`). |
| 4 | Local deploy runs **only local models**, tuned to the hardware | Ollama and llama.cpp run natively with Metal on macOS, and as CUDA containers on NVIDIA. |
| 5 | Local knowledge base = the existing **`../storage/qdrant`** | Qdrant stays the vector store in the local deploy. |
| 6 | Stateless cloud | Static site on S3 and CloudFront, API Gateway (HTTP API), Lambda (FastAPI through **Mangum**), DynamoDB on-demand, S3 Vectors, Bedrock. |
| 7 | **Remove DeepSeek** | One OpenAI-compatible LLM client: gpt-oss on Bedrock in the cloud, gpt-oss on Ollama locally. |
| 8 | Conversations stored with **high availability** | DynamoDB (3 availability zones, point-in-time recovery) plus a versioned S3 replica through DynamoDB Streams. |
| 9 | IaC with **Terraform**; DNS in **Route 53** (domain registered elsewhere) | A Route 53 hosted zone; you point the registrar's NS records at it. |

### Decisions already taken (2026-12-16 review)

- **DynamoDB in both deploys.** The local deploy runs DynamoDB Local, so there is one data layer and Mongo is removed.
- **Cloud ingestion covers all source types, including audio and video.** The **admin supplies the file**: for YouTube, the admin downloads it and uploads it. Large files go up through **S3 multipart upload**. Transcription uses Amazon Transcribe, which accepts audio and video directly, so there is no ffmpeg and no yt-dlp.
- **Raw source files are not kept.** After ingestion the uploaded file is deleted. The `sources` table keeps only a **reference**: filename, URL, SHA-256, size and type. This applies to both the RAG KB and the profiles KB.
- **Auth:** the custom JWT stays, with **both Google sign-in and email/password**. Email goes through SES; secrets go in SSM Parameter Store.
- **Lambda packaging:** **zip + layers**, not container images. FastAPI runs on Lambda through **Mangum**, the ASGI to Lambda event translation layer (§4.4).
- **Region:** us-east-2. Reranking can be called from any region that supports it (default us-west-2).
- **No CI/CD for now.** Deploys run with `make cloud-deploy` from a laptop.

## 2. Cloud architecture (AWS)

```
Browser ─► Route 53 ─► CloudFront ─┬─ /*      ─► S3 static site (React build, OAC)
                                   └─ /api/*  ─► API Gateway (HTTP API, throttled)
                                                   └─► API Lambda (FastAPI + Mangum, arm64 zip + layers)
                                                         ├─► Bedrock  gpt-oss-120b / 20b   (OpenAI-compatible endpoint)
                                                         ├─► Bedrock  Titan Text Embeddings v2
                                                         ├─► S3 Vectors  (index: kb, profiles)
                                                         ├─► bedrock-agent-runtime Rerank  (us-west-2)
                                                         ├─► DynamoDB  (on-demand)
                                                         ├─► SES  (verification / reset email)
                                                         └─► SQS ingest queue ─► Ingest Lambda (zip + layers)
Admin browser ─► S3 uploads (multipart, presigned parts; deleted after ingest) ┘   ├─► Amazon Transcribe (audio / video)
                                                                                    └─► Titan ─► S3 Vectors · DynamoDB(sources)
DynamoDB Streams ─► Archiver Lambda ─► S3 conversation archive (versioned replica)
```

### 2.1 Components

| Component | Choice | Why |
|---|---|---|
| Static site | S3 (private) + CloudFront with Origin Access Control, SPA fallback 403/404 → `/index.html` | The frontend is a pure Vite SPA with no SSR. Within the free tier it costs about $0. |
| API entry | **API Gateway HTTP API**, behind CloudFront at `/api/*` | $1.00 per million requests (REST costs $3.50) and has stage and route throttling (cost guard). Same origin as the site, so no CORS. Hard 30 s integration limit: chat turns are budgeted to 25 s or less (§8). Mangum does not stream, so streaming is out of scope (chat is non-streaming today). |
| API compute | **One Lambda**: the existing FastAPI app wrapped by **Mangum** (`handler = Mangum(app)`), **zip + layers**, arm64, 1024 MB, 30 s timeout, reserved concurrency of about 10 | Minimal code change, and the same app runs locally under uvicorn. Mangum is pure Python, needs no extension or layer, and works with SnapStart. Layers keep the code zip tiny (fast deploys). arm64 is 20 % cheaper. Reserved concurrency caps worst-case spend. See §4.4. |
| LLM | **Bedrock gpt-oss** through the OpenAI-compatible endpoint (`bedrock-mantle.us-east-2.api.aws/v1`) | One client for cloud and local (Ollama exposes the same API). Price and quality are on par with DeepSeek V4 (see §5). |
| Embeddings | **Titan Text Embeddings v2**, 1024 dims, normalized | $0.02 per 1M tokens, in-region. |
| Vector store | **S3 Vectors**: one vector bucket with indexes `kb-chunks` and `profiles-chunks` (names need ≥ 3 chars), cosine, 1024 dims | Serverless with no minimum cost. The 7k-chunk KB costs under $0.01 a month to store. |
| Reranker | **`bedrock-agent-runtime` `Rerank`** with `amazon.rerank-v1:0`, called in **`RERANK_REGION`** (default us-west-2) | No rerank models exist in us-east-2 (verified). Any supported region works; us-west-2 is the nearest. |
| Database | **DynamoDB on-demand**, PITR on for conversations and messages | Pay per request, multi-AZ by default. See §6. |
| Conversation replica | DynamoDB Streams → Archiver Lambda → **S3 archive** (versioned, lifecycle to Glacier Instant Retrieval after 90 days) | Meets "replica on S3" with nothing to run. The object layout also makes per-user erasure easy. |
| Uploads | **S3 multipart upload**: the API creates the upload and presigns each 10 MB part; the browser `PUT`s the parts in parallel (resumable); the API completes the upload and enqueues an SQS job. Files under 10 MB use a single presigned `PUT`. | Gets around the 6–10 MB Lambda and API Gateway payload limits. Admin files can be large videos (up to about 2 GB). |
| Ingestion | **Ingest Lambda**, zip + layers (pymupdf, bs4, chunker), 2 GB, 15 min, SQS batch size 1, DLQ after 3 tries. **Deletes the raw file** after success and keeps only the reference. | Replaces the in-process `ThreadPoolExecutor`; Lambda freezes once the response is sent, so the current background jobs would die. No ffmpeg or yt-dlp: the admin supplies the file and Transcribe reads video directly. |
| Transcription | **Amazon Transcribe** as an async job reading the uploaded audio or video from S3 (mp3, mp4, m4a, wav, flac, ogg, webm), output to S3; an S3 event re-enqueues stage 2 | Handles media longer than Lambda's 15 minutes. $0.024 per minute. The transcript is deleted after chunking, too. |
| Email | **SES** (domain identity, DKIM through Route 53) | Replaces SMTP. You need to request SES production access, which takes about a day. |
| Secrets | **SSM Parameter Store** SecureString | Free, unlike Secrets Manager at $0.40 per secret per month. |
| DNS and TLS | Route 53 hosted zone; ACM certificate in **us-east-1** for CloudFront | The domain was bought elsewhere: copy the 4 NS records to the registrar. |
| Observability | CloudWatch Logs with 14-day retention, metric alarms (5xx, throttles, Lambda errors, DLQ depth), **AWS Budgets** alerts | Cheap. Keeping retention short keeps log storage near $0. |
| IaC | Terraform ≥ 1.10, S3 state backend with `use_lockfile` (no DynamoDB lock table) | The lock is native in S3 now. |

Deliberately **not** used, because of cost and YAGNI: VPC and NAT ($32+ per month), WAF ($5+), OpenSearch, Aurora, Cognito, Step Functions, Secrets Manager, provisioned concurrency, container images and ECR, CI/CD.

## 3. Local architecture

```
Browser ─► frontend (nginx: static + /api proxy) ─► backend (FastAPI, same image as Lambda)
                                                      ├─► Qdrant          ../storage/qdrant   (existing KB)
                                                      ├─► DynamoDB Local  ../storage/dynamodb
                                                      ├─► local disk      ../storage/uploads  (blob adapter)
                                                      ├─► Mailpit         (dev email)
                                                      └─► model host:  Ollama  (qwen3:8b, bge-large)
                                                                       llama.cpp server (bge-reranker-v2-m3)
                                                                       whisper.cpp server (large-v3-turbo, audio/video ingest)
```

**Model host per machine**

| Hardware | How it runs | Why |
|---|---|---|
| **macOS, Apple Silicon** (your M4 Pro, 24 GB) | Ollama and llama.cpp installed **natively** (Homebrew), using Metal. Compose reaches them at `host.docker.internal`. | Docker on macOS cannot use the GPU, so containerized models would be CPU-only and slow. |
| **Linux + NVIDIA** | Compose profile `nvidia`: `ollama/ollama` and `ghcr.io/ggml-org/llama.cpp:server-cuda` with GPU reservations | Both run on CUDA. |
| CPU only | Compose profile `cpu`, with `qwen3:8b` | Fallback; slow. |

**Local LLM: lighter than gpt-oss.** `models.sh` picks the model by available memory:

| Machine memory (unified or VRAM) | Model | Download |
|---|---|---|
| ≥ 16 GB (your M4 Pro, 24 GB) | **`qwen3:8b`** for answer, router and memory | ~5.2 GB |
| < 16 GB, or CPU only | `qwen3:8b` (slow; no smaller model is supported) | 5.2 GB |

Qwen3 is chosen for its instruction following, reliable JSON for the router, and multilingual replies (the prompts say "reply in the user's language"). It runs with thinking disabled (`think: false`) for latency. **Gemma 3 4B and Granite are alternatives**, compared in the eval (Q1); the model is a single env value. Tags and sizes are checked against ollama.com/library during L1.

Total on the M4 Pro: qwen3:8b (~5.2 GB) + `bge-large` (~0.7 GB) + bge-reranker-v2-m3 Q8 GGUF (~0.6 GB) ≈ **6.5 GB**. whisper.cpp `large-v3-turbo` (~1.6 GB) loads only while ingesting media; its `--convert` flag uses the model host's ffmpeg to decode video. That leaves ample room for the Docker VM and the rest of the machine.

Local and cloud LLMs differ (Qwen3 vs gpt-oss). That's acceptable because prompts avoid model-specific formats, and the control-token guardrail (§8) strips both families' special tokens.

**Embedding parity check (required):** the existing Qdrant KB was built with `BAAI/bge-large-en-v1.5` from TEI (CLS pooling, normalized). Before switching to Ollama's `bge-large`, compare embeddings for a sample of 200 stored chunks; mean cosine must be ≥ 0.99. If it fails, re-embed the local KB with the same migration script (§7).

## 4. Backend design

### 4.1 Ports and adapters (the only seams)

| Port | Local adapter | AWS adapter |
|---|---|---|
| `LLM` | Ollama, OpenAI-compatible | Bedrock gpt-oss, OpenAI-compatible: **the same class with a different `base_url` and auth** |
| `Embedder` | Ollama `/api/embed` | Bedrock Titan v2 `InvokeModel` |
| `VectorStore` | Qdrant | S3 Vectors |
| `Reranker` | llama.cpp `/v1/rerank` | `bedrock-agent-runtime.rerank` |
| `BlobStore` | local directory | S3 (presigned URLs) |
| `JobQueue` | in-process worker thread | SQS |
| `Transcriber` | whisper.cpp server on the model host (Metal or CUDA, `large-v3-turbo`) | Amazon Transcribe (async job) |
| `Mailer` | SMTP to Mailpit | SES |
| `Repositories` | **DynamoDB** (endpoint = DynamoDB Local) | **DynamoDB** |

DeepSeek, `langchain-deepseek`, the Cloudflare embeddings and Whisper, TEI, the HF inference fallback, and the unused `embedding/` Lambda stub are all **deleted**.

### 4.2 Chat turn (both deploys)

1. Auth (JWT) and input guardrails (§8).
2. The **router** (gpt-oss-20b, JSON validated by Pydantic) returns the intent and a rewritten query.
3. For `question`: embed the query, then vector search for the top 30 (with the relevance floor), then **rerank**, keeping the top 6 that score at least the minimum.
4. **Answer** (gpt-oss-120b in the cloud, qwen3:8b locally) with the grounded, decline, meta or small-talk prompt.
5. Output guardrails (citation validation, empty or leaked-reasoning checks).
6. Persist the turn. Memory summarisation (gpt-oss-20b) runs only when the 2,000-token window overflows.

**Changes to the current pipeline (for review):**
- **In-process BM25 is dropped.** It needs the whole corpus in RAM, which doesn't fit stateless Lambda. Dense search plus a cross-encoder reranker usually matches or beats dense plus BM25 fusion. This will be checked with `scripts/eval` on the current question set before and after.
- **The profile augmentation is computed when the profile is saved**, not on every turn. It is stored on the user item. This removes 7 embeddings and 7 vector queries per chat turn.
- **The memory import bug is fixed.** On `main` today, `src/core/memory/` shadows `memory.py`, and `from src.core.memory import roll_window` raises an ImportError, so chat is broken.

### 4.3 Why reranking goes to another region

`list-foundation-models --region us-east-2` shows no rerank models, and the `Rerank` call is refused there. The reranker builds its `bedrock-agent-runtime` client in `RERANK_REGION` and sends the model ARN for that region. The default is `us-west-2`; any rerank-supported region works (us-west-2, ca-central-1, eu-central-1, ap-northeast-1). Each call carries about 30 chunks of text, a few KB, so the added latency is about 60–80 ms.

### 4.4 Lambdas: zip + layers

| Function | Code zip | Layers | Trigger | Size |
|---|---|---|---|---|
| `api` | `responsible_rag` package + `lambdas/api_handler.py` (`handler = Mangum(app, lifespan="off")`) | `deps-core`, `deps-api` (includes `mangum`) | API Gateway HTTP API (payload v2) | 1024 MB, 30 s, reserved concurrency of about 10 |
| `ingest` | same package | `deps-core`, `deps-ingest` (pymupdf, bs4, lxml, chunker) | SQS (batch 1) | 2048 MB, 15 min, 2 GB `/tmp` |
| `archiver` | handler only | `deps-core` | DynamoDB Streams (conversations) | 256 MB, 60 s |

**Layer strategy:**
- Layers are built with `uv pip install --python-platform aarch64-manylinux2014 --target …` from the locked requirements. They are content-hashed, so a layer is republished only when its lock changes, and a code-only deploy uploads a few hundred KB.
- Lambda limit: 250 MB unzipped for code plus all layers. The build fails if a function exceeds **200 MB**, keeping headroom.

**Execution time (cold and warm):**
- Clients (boto3, HTTP) and settings are created once at import, outside the handler, and reused across invocations. Connections are kept alive.
- Heavy modules are imported lazily: `api` never imports the ingestion loaders.
- The runtime is arm64 at 1024 MB (more memory gives more CPU) and Python 3.13.
- **SnapStart for Python** is evaluated in B4: it snapshots the initialised function, with the FastAPI app and clients built at import, and can cut cold starts substantially. It is kept only if its cache and restore charges stay under $1 per month. Clients created before the snapshot must be refreshed in an `after_restore` hook. Credentials and connections are not reused across restores.
- There is no provisioned concurrency, because of cost.

**Local deploy:** the same `responsible_rag` package runs in a plain `python:3.13-slim` docker image under uvicorn. The Dockerfile is local-only.

## 5. LLM choice — DeepSeek-class price, Bedrock us-east-2

Prices are on-demand, USD per 1M tokens (input / output), from the AWS Price List API for us-east-2 on 2026-12-16.

| Model | In / Out | Notes |
|---|---|---|
| *DeepSeek V4 Flash (reference, DeepSeek API)* | *0.14 / 0.28* | *What we are replacing* |
| **gpt-oss-120b** ⭐ answer model | 0.15 / 0.60 | Strong reasoning and instruction following, open weights. `reasoning_effort` is configurable. |
| **gpt-oss-20b** ⭐ router and memory | 0.07 / 0.30 | Fast and cheap for JSON routing and summaries. |
| **Qwen3-235B-A22B-2507** ⭐ fallback | 0.22 / 0.88 | Strongest multilingual option at this price. A different model family is a sensible failover when gpt-oss is throttled. |
| Gemma 4 31B | 0.14 / 0.40 | Cheapest good multilingual option. Worth adding to the eval. |
| Nemotron Super 3 120B | 0.15 / 0.65 | Comparable to gpt-oss-120b. |
| Qwen3-Next-80B-A3B | 0.14 / 1.20 | Fast, but output costs more. |
| Kimi K2.5 / GLM-5 | 0.60+ / 2.2+ | More capable, but 4× the price. Not needed for grounded RAG. |

**Recommendation:** gpt-oss-120b to answer, gpt-oss-20b to route and summarise, Qwen3-235B as fallback. All are reached through the one OpenAI-compatible endpoint, so a model swap is a config change. `scripts/eval` runs the current question set against each candidate before we lock it in. Locally: `qwen3:8b` (§3).

## 6. Data model (DynamoDB, both deploys)

One table per entity, chosen for readability. On-demand tables cost $0 when idle.

| Table | Keys | Notes |
|---|---|---|
| `users` | PK `user_id` (UUID) · GSI `email` | Holds the account, `profile` (map), `consent` (map) and the cached `profile_prompt`. 1:1 data is stored inline, so the old profiles and consent collections disappear. There is no PII in keys. |
| `conversations` | PK `user_id`, SK `conversation_id` (ULID) · LSI `updated_at` | Includes `memory`, `message_count`, `title`. Without chat-history consent, items get a `ttl` of +1 h, replacing the in-process ephemeral store. |
| `messages` | PK `conversation_id`, SK `created_at#message_id` | Holds citations. Same `ttl` rule. Assistant messages carry a **`trace`** map (§8.1). |
| `sources` | PK `source_id` | The **KB catalogue** for both the RAG and profiles KBs (`kb` attribute). It holds metadata and status (`uploading`, `processing`, `transcribing`, `indexed`, `error`) plus the **reference to the original**: `original_filename`, `url` (for example the YouTube link the admin downloaded from), `sha256`, `size_bytes`, `content_type`, `ingested_at`. **The raw file itself is not stored.** The SHA-256 also detects duplicate uploads. This table replaces "scroll the whole Qdrant collection to list sources". Vectors carry only `source_id`, `chunk_text` and citation fields. |
| `feedback` | PK `feedback_id` (ULID) · GSI `conversation_id` | Ratings and general feedback. Admins can now read it. |
| `alerts` | PK `alert_id` | Written by ingest failures, budget alarms and DLQ alarms. Today nothing writes alerts. |
| `rate_limits` | PK `user_id#window` | Per-user quotas, with TTL. |

- **Admin stats:** a `Scan` with a projection over `users` and `sources`. That is trivial at this scale, so no counters are needed (YAGNI).
- **Erasure:** delete the user's items, then the Archiver gets `REMOVE` events and deletes the S3 objects. Non-current versions expire after 30 days, so erasure completes within 30 days.
- **Archive layout:** `s3://<archive>/conversations/<user_id>/<conversation_id>.json`, a full snapshot rewritten on each turn. It is research-ready and uses no emails in paths.

## 7. Migration scripts (`scripts/migrate/`)

| Script | What it does |
|---|---|
| `reembed_kb.py` | Reads every point from Qdrant (`../storage/qdrant`, `rag_kb_collection` and `rag_profiles_collection`). Re-embeds `page_content` with the **target embedder** (Titan v2, or Ollama for local), then writes to the **target vector store** (S3 Vectors or Qdrant) in batches of 500. It backfills the `sources` table from the payloads. The script is idempotent: the key is `source_id` plus the chunk hash. It supports `--dry-run`, resumes after interruption, and reports counts and cost. It skips placeholder points (blank text or zero vectors). |
| `mongo_to_dynamodb.py` | One-off: Mongo dump to DynamoDB tables (email to UUID mapping, inlined profile and consent). |

Re-embedding cost: about 7k chunks × 400 tokens ≈ 2.8M tokens × $0.02/M ≈ **$0.06**.

## 8. Guardrails — essential, against LLM failure

| Layer | Guardrail |
|---|---|
| **Abuse / cost** | API Gateway throttling (rate 10 rps, burst 20). Lambda reserved concurrency. Per-user quotas in DynamoDB (for example 30 turns per hour and 200 per day). Question length ≤ 4,096 chars. AWS Budgets alerts at $10, $25 and $50. |
| **Prompt injection** | Retrieved chunks, memory and profile text go in delimited `<context>` blocks, treated as data. User text and documents are stripped of gpt-oss/harmony control tokens (`<\|...\|>`). The system prompt is never echoed. |
| **LLM call** | Hard timeouts within a **25 s turn budget** (API Gateway HTTP API limit is 30 s): router 5 s, answer 18 s. The remaining time covers retrieval and rerank. `max_tokens` caps. 2 retries with jittered backoff on 429 and 5xx. Fallback model (gpt-oss-120b → Qwen3-235B). Answers default to `reasoning_effort=low`. |
| **Structured output** | Router JSON is validated with Pydantic. On failure the request falls back to intent `question` with the raw query, as today. |
| **Grounding** | With no chunks above the rerank threshold, the **decline template** is used without an LLM call. The citation validator removes `[n]` markers that don't match retrieved context. Answers that cite nothing get an "unverified" flag, logged for review. |
| **Output** | Empty, truncated or reasoning-leak answers (gpt-oss "analysis" channel) are detected and replaced by a safe fallback message. There is a length cap. |
| **Failure UX** | Typed errors with correlation IDs (already in the code). The reranker or profile augmenter degrades instead of failing the turn. |

Optional, not planned: `gpt-oss-safeguard-20b` moderation on input (about $0.0001 per turn) if the ethics review asks for content moderation.

### 8.1 Traceability — turn traces on the admin dashboard (no MLflow or tracing service)

Every assistant message stores a `trace` map next to the answer, in the same DynamoDB item. It costs about $0, adds no extra request, and inherits the message's TTL, erasure and S3 archive.

| Field | Content |
|---|---|
| `question` | User text as received, after control-token stripping |
| `intent`, `search_query` | Router output |
| `retrieved` | For each chunk kept: `source_id`, title, chunk text, dense score, rerank score, and whether it was cited |
| `dropped` | Count of candidates below the relevance floor or rerank minimum |
| `answer` | Final answer (also the message content) |
| `models` | Router, answer and fallback used; tokens in and out; latency per stage (ms) |
| `guardrails` | Flags: declined (no context), citations removed, unverified, truncated, fallback used, error code |

**Admin view.** The admin dashboard gets a **Turn review** page, filterable by date, flag, source and model, that opens a turn to show question → retrieved chunks with scores → answer.
- **Admins always see the full turn** (question, search query, chunk text, answer) for quality review; each `[n]` in the answer links to retrieved chunk n. **Consent gate:** `research_data_consent` gates the research export (data leaving the app); the Turn review shows it as an informational badge. (User decision, 2026-12-16.)
- **Ephemeral turns** (no chat-history consent, 1 h TTL) are traced the same way and expire with the message.

CloudWatch keeps only operational logs: errors, correlation IDs and latency, no content.

## 9. Cost estimate (us-east-2, list prices, USD/month)

**Per chat turn (question intent):**

| Item | Assumption | Cost |
|---|---|---|
| Router, gpt-oss-20b | 900 in / 80 out | $0.00009 |
| Answer, gpt-oss-120b | 3,500 in / 450 out | $0.00080 |
| Rerank, Amazon Rerank 1.0 | 1 query (≤ 100 docs) | $0.00100 ⚠ |
| Memory summary, gpt-oss-20b | every ~6 turns | $0.00003 |
| Query embedding + S3 Vectors query | — | < $0.00001 |
| Lambda (1 GB × ~5 s, arm64) + API Gateway HTTP API | — | $0.00007 |
| DynamoDB (~6 writes, ~4 reads) + Streams + archive PUT | — | $0.00002 |
| **Total per turn** | | **≈ $0.002** |

The reranker is about half the per-turn cost. Its price ($1 per 1,000 queries) comes from a third-party listing, so check it on the Bedrock pricing page. If the eval shows it adds little, dropping it halves LLM-side spend.

**Monthly:**

| Scenario | Turns/month | Variable | Fixed* | **Total** |
|---|---|---|---|---|
| Idle / dev | 0 | $0 | ~$2 | **~$2** |
| Pilot (≈100 users) | 3,000 | ~$6 | ~$2 | **~$8** |
| Study scale (≈1,000 users) | 30,000 | ~$60 | ~$3 | **~$63** |

\* Fixed: Route 53 zone $0.50, CloudWatch logs and alarms ~$0 (under the 5 GB log and 10 alarm free tiers), Lambda layers and code (S3-backed, no ECR) ~$0, S3 (site, archive) < $0.20, uploads ~$0 (deleted after ingest), S3 Vectors storage < $0.01, DynamoDB storage and PITR < $0.10. CloudFront, Lambda and SQS stay inside the always-free tiers at these volumes. API Gateway's free tier only applies in the first 12 months.

**One-off and ingestion:**
- KB re-embedding: ≈ $0.06.
- Each 1 h of audio or video transcription: $1.44 (Transcribe).
- S3 multipart uploads: storage is billed only for the minutes until ingestion deletes the file. Incomplete multipart uploads are aborted after 1 day by a lifecycle rule.
- Document embedding: ≈ $0.01 per 100 pages.
- Domain: paid at your registrar.

**Local deploy:** $0 cloud cost.

## 10. Repository layout (target)

```
backend/                     FastAPI app, one Python package
  src/responsible_rag/
    api/                     routes, schemas, deps, security
    rag/                     chain, router, prompts, retrieval, memory, profiles, guardrails
    ingest/                  loaders, chunker, worker, transcription
    adapters/                llm, embeddings, vectors, rerank, blob, queue, mail
    data/                    DynamoDB repositories + models
    config.py
  lambdas/                   api_handler.py (Mangum), ingest_handler.py, archiver_handler.py
  layers/                    deps-core.txt, deps-api.txt, deps-ingest.txt + build.sh (zip + layers)
  tests/                     (moved from /tests)
  Dockerfile                 local deploy only (uvicorn)
  pyproject.toml
frontend/                    unchanged layout (Vite + React)
cloud/                       Terraform
  main.tf variables.tf outputs.tf backend.tf
  modules/  edge/ api/ data/ vectors/ ingest/ archive/ dns/ observability/
local/                       docker-compose.yml, compose.nvidia.yml, models.sh, .env.example
scripts/
  migrate/                   reembed_kb.py, mongo_to_dynamodb.py
  eval/                      eval_chat.py, (question sets)
docs/
  architecture/              this file + architecture.excalidraw
  runbooks/                  local.md, deploy-aws.md, dns.md, backup-restore.md
work/                        agent work board (specs, tasks, status)
Makefile                     make local-up · make test · make cloud-plan · make cloud-deploy
```

**Deleted:**
- `embedding/` (unused stub)
- `docker/mongo-*`, `Caddyfile`, `docker-compose.prod.yml`, and **`.github/workflows/` (both CI and the EC2 deploy; no CI/CD for now)**
- YouTube download code (`pytubefix`, `yt-dlp`), ffmpeg, and the `/metadata?url=` YouTube lookup. The admin supplies files.
- `../storage/resources` as an input to the cloud. Raw files are referenced, not stored.
- Mongo and Qdrant backup scripts. Replaced by DynamoDB PITR and the S3 archive; Qdrant is local only.
- Debug scripts (`_debug_payload.py`, `stress_test_tei.py`, `concurrent_vector_test.py`, `repair_vectordb.py`)
- The stale README sections

## 11. Open questions for review

Resolved on 2026-12-16:
- Rerank from any supported region (default us-west-2).
- The admin supplies video and audio files through multipart upload.
- Keep Google sign-in and email/password.
- No CI/CD.
- Raw KB files are referenced, not stored.
- Lambdas are zip + layers.
- Locally, use a lighter LLM (qwen3:8b).

- Admin account: a normal `role=admin` user (bcrypt), seeded on first admin login from `AUTH__ADMIN_EMAIL` / `AUTH__ADMIN_PASSWORD` (SSM on AWS).
- **Data retention: forever.** Stored conversations do not expire (ephemeral, no-history chats still expire after 1 h).
- **Maximum upload size: 2 GB** (Transcribe's per-file limit; longer recordings must be split).
- Turn review: admins always see full turn content. Research-data consent gates the research export and the reader's demographic profile, which turn detail shows only with consent.
- Password reset sends the token and new password in the JSON body, never the URL. Passwords are 8+ characters and at most 72 bytes (bcrypt's limit), enforced server-side.
- Upload hashing uses `@noble/hashes` (audited) instead of a hand-written SHA-256.

Still open: none.
