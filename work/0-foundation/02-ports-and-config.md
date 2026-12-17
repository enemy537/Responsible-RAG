Status: done

# F1 — Ports, config and adapter selection

**Goal:** Define the port interfaces and a typed config that selects adapters by `APP_ENV` (`local` or `aws`), so phase 1 tracks can build adapters in parallel.
**Spec:** §4.1.
**Owns:** `backend/src/responsible_rag/config.py`, `backend/src/responsible_rag/adapters/__init__.py`, `adapters/ports.py`, `adapters/factory.py`, `local/.env.example` (adapter keys only).
**Depends on:** F0

## Acceptance criteria
- [x] Ports are `typing.Protocol` classes: `LLM`, `Embedder`, `VectorStore`, `Reranker`, `BlobStore` (incl. multipart), `JobQueue`, `Transcriber`, `Mailer`. Each has only the methods the current code uses.
- [x] `config.py` (pydantic-settings) contains no DeepSeek, Cloudflare, TEI or HF keys. Each adapter has a nested settings group. Secrets are read from env, which is populated from SSM in AWS.
- [x] `factory.py` builds adapters lazily per process (Lambda-safe singletons). Unknown combinations fail fast at startup.
- [x] Unit tests cover adapter selection for both environments. Adapters may be stubs that raise `NotImplementedError`; phase 1 fills them in.

## Notes
**Result.** `make test`: 241 passed, 14 skipped (232 before + 9 new in `backend/tests/test_adapter_selection.py`); `make lint` clean. `example.env` moved to `local/.env.example` (git mv) and rewritten.

**Profiles.** Defaults on `APP_ENV` (not one env file per deploy): the group models default to the local profile and `_AWS_PROFILE` in `config.py` is deep-merged *under* explicit env when `APP_ENV=aws`. One file shows both profiles side by side, Terraform only needs to set `APP_ENV=aws` plus resource names (bucket, queue URL, table prefix), and any single value still overrides with `GROUP__FIELD` (`env_nested_delimiter="__"`).

**Settings shape.** `cfg.llm`, `cfg.embeddings`, `cfg.vectors`, `cfg.rerank`, `cfg.blob`, `cfg.queue`, `cfg.transcribe`, `cfg.mail`, `cfg.dynamodb`, `cfg.auth`, `cfg.limits`. Providers are `Literal` types, so a typo fails at load. Kept flat (still valid): `frontend_url`, chunking, `retrieval_min_relevance`, `memory_*`, `chat_history_*`, `ephemeral_*`. Terraform must set: `BLOB__BUCKET`, `QUEUE__QUEUE_URL`, `VECTORS__S3VECTORS_BUCKET`, `DYNAMODB__TABLE_PREFIX`, `MAIL__FROM_ADDRESS`, `AUTH__*` secrets (from SSM). Region fields (`*.aws_region`, `dynamodb.region`) default to us-east-2; only `rerank.region` differs (us-west-2).

**LEGACY flat fields** (marked in `config.py`, delete with the owner): B1: `llm_model`, `llm_profile`, `llm_temperature`, `deepseek_api_key`. B2: `embedding_model`, `embedding_provider`, `local_embedding_url`, `huggingfacehub_api_token`, `cloudflare_*`, `qdrant_*`, `vec_weight`, `bm25_weight`, `reranker_*`. D1: `mongo_uri`, `mongo_db`. D1/D2: `auth_secret_key`, `auth_algorithm`, `auth_token_expire_minutes`, `admin_email`, `admin_password`, `google_*`. B3/L1: `smtp_*`, `resources_dir`, `upload_dir`, `domain`. `.env.example` has a matching LEGACY block. No code outside Owns was changed.

**Factory.** `REGISTRY` in `adapters/factory.py` maps port -> provider -> `module:Class`; `validate()` raises `ValueError` on an unregistered provider; `get_llm/get_embedder/get_vector_store/get_reranker/get_blob_store/get_job_queue/get_transcriber/get_mailer` are `functools.cache`d, import lazily and call `Class(settings)` (every adapter takes the full `Settings`). `reset_cache()` for tests. Call `validate()` at app startup. The adapter classes below do not exist yet, so getters raise a clear "not available" error until they land.

**What each adapter author must create** (class name and module are the contract; change `REGISTRY` if you need otherwise, it is yours to edit via request to F1 owner or just edit that dict):
- B1: `adapters/llm.py: OpenAICompatibleLLM` (`complete(messages, role=..., max_tokens, timeout)`; per-role model and defaults from `cfg.llm`; retries and fallback inside).
- B2: `adapters/embeddings/ollama.py: OllamaEmbedder`, `embeddings/bedrock.py: TitanEmbedder`, `vectors/qdrant.py: QdrantVectorStore`, `vectors/s3vectors.py: S3VectorStore`, `rerank/llamacpp.py: LlamaCppReranker`, `rerank/bedrock.py: BedrockReranker`. B2 must delete the existing `adapters/embeddings.py` and `vector_store.py` modules when creating the packages (name clash). Logical index names are `"kb"` and `"profiles"`; each adapter maps them to its collection/index name. `VectorRecord.metadata` must carry `source_id` for `delete_by_source`. `cfg.rerank.candidates/top_n/min_score` are read by the retriever, not the adapter.
- B3: `adapters/blob.py: LocalBlobStore, S3BlobStore`; `adapters/queue.py: LocalJobQueue, SqsJobQueue`; `adapters/transcribe.py: WhisperCppTranscriber, AwsTranscriber`. `Transcriber.result` returns `None` while running and raises `ports.TranscriptionError` on failure.
- Mailer: `adapters/mail.py: SmtpMailer, SesMailer` has NO owner in the work board. Request: assign it (suggest B3 or D2, which touch auth email flows).
- Value objects live in `ports.py`: `VectorRecord`, `VectorHit`, `RerankResult(index, score)`, `UploadHandle`, `PresignedPart`, `CompletedPart`.

**Unverified.** AWS model IDs in `_AWS_PROFILE` (`openai.gpt-oss-120b`, `openai.gpt-oss-20b`, `qwen.qwen3-235b-a22b-2507`) and the Bedrock endpoint are assumed from the spec; B1 must confirm them against the live account. Local llama.cpp/whisper ports (8081/8082) are placeholders for L1 to settle.
