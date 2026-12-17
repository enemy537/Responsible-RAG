Status: review

# B2 — Embeddings, vector store and reranker adapters; drop BM25

**Goal:** Implement the local and AWS adapters for retrieval and simplify the retriever to dense search, then rerank.
**Spec:** §4.1, §4.2, §4.3.
**Owns:** `adapters/embeddings/`, `adapters/vectors/`, `adapters/rerank/`, `rag/retrieval.py`, `rag/profiles.py`, related tests.
**Depends on:** F1

## Acceptance criteria
- [x] Embedders: Ollama (`bge-large`) and Bedrock Titan v2 (1024 dims, normalized). Both validate vectors as the current `validate_embedding` does.
- [x] Vector stores: Qdrant (existing `rag_kb_collection` and `rag_profiles_collection` payload layout) and S3 Vectors (indexes `kb` and `profiles`). Both have the same `search(vector, k, filter)` → chunks + metadata.
- [x] Rerankers:
  - local: llama.cpp `/v1/rerank`
  - AWS: `bedrock-agent-runtime.rerank` with the client in `RERANK_REGION` and `amazon.rerank-v1:0`
  - on any failure, degrade to first-stage order.
- [x] Retriever: top 30 dense results above the floor, then rerank, keeping at most 6 at or above the minimum score. `rank_bm25` and the in-RAM corpus are removed.
- [x] The profile augmentation runs when the profile is saved, and the result is stored on the user. No embeddings are computed per chat turn for profiles.
- [x] Do **not** touch source listing or the `SourceService` catalogue (D1 owns them). Delete the old `adapters/embeddings.py` and `adapters/vector_store.py` once nothing imports them, and update their importers in `rag/` and `ingest/`.

## Notes
**Result.** 22 new/updated tests pass (`tests/test_retrieval_adapters.py` 20, `tests/test_retrieval.py` 2). Full suite: 238 passed, 14 skipped, 5-6 failures that move between runs (`test_chat_history_consent`, `test_chat_service`, `test_chat_guide`, `test_lambda_api_handler`), all in other agents' in-progress paths. Lint clean for my files; one remaining ruff import-order error is in `test_chat_guide.py` (not mine).

**Built.** `adapters/embeddings/{__init__,ollama,bedrock}.py` (validation helpers moved to the package `__init__`), `adapters/vectors/{qdrant,s3vectors}.py`, `adapters/rerank/{llamacpp,bedrock}.py`, `rag/retrieval.py` (`Retriever`), `rag/profiles.py`. Deleted: `adapters/embeddings.py`, `rag/reranker.py`, `tests/test_reranker.py`. S3 Vectors `query_vectors` is not implemented by moto, so search is stub-tested and put/list/delete use moto. Qdrant tests use the in-memory client.

**Retriever.** `Retriever(embedder, store, reranker|None, settings).retrieve(query) -> list[Document]` (also `retrieve_scored`). Dense top `rerank.candidates` with cosine >= flat `retrieval_min_relevance` (0.40, now dense-only) -> rerank -> `rerank.top_n` with score >= `rerank.min_score`. Reranker error or `None` -> first-stage top_n. `rag/chain.py` was edited only at construction and `_retrieve` (B1: keep those lines if you rewrite the chain).

**Profiles.** `rag.profiles.build_profile_prompt(profile, *, evidence_search=None, user_query="", retrieved_documents="") -> str` is pure without a hook. Hook for D1: on profile save call `ProfileAugmenter(get_embedder(), get_vector_store()).build_prompt(profile_dict)` and store the string on the user (keys as `STANDARD_PROFILE`; map stored fields with `rag.profile_prompt.map_profile_to_generation`). The template no longer ends with RETRIEVED CONTEXT / TASK unless a query or context is passed (previews only). **Not done, D1/B1:** `rag/profile_prompt.py::build_profile_prompt(profile_doc, generator, query)` (same name, per-turn) and `api/routes/chat.py` still generate the prompt every turn; switch chat to the stored prompt. `ProfileGeneratorService` was only re-wired to the new factory (same `generate_prompt` API, used by the preview route).

**Config.** Removed the B2 legacy fields (TEI/HF/Cloudflare/flat Qdrant/weights/`reranker_*`) and their `.env.example` lines. Changed `s3vectors_kb_index`/`s3vectors_profiles_index` defaults to `kb-chunks` / `profiles-chunks`: S3 Vectors rejects names under 3 chars, so `kb` was invalid. Logical port names stay `kb` / `profiles`.

**Terraform (C-tasks).** S3 Vectors indexes: float32, 1024 dims, cosine, `nonFilterableMetadataKeys` must include `chunk_text` (and long citation fields) so `source_id` stays under the 2 KB filterable limit. Text is stored in metadata key `chunk_text`; `VectorHit.text` is rebuilt from it. IAM: `s3vectors:PutVectors/QueryVectors/DeleteVectors/ListVectors/GetVectors` (query with metadata needs GetVectors), `bedrock:InvokeModel` on Titan v2 in us-east-2, `bedrock:Rerank` + `bedrock:InvokeModel` on `amazon.rerank-v1:0` in us-west-2.

**Resolved (dependency cleanup, see B4 Notes):** `adapters/vector_store.py` and the broken scripts are deleted, and the listed packages are removed. Original note: **Not deleted: `adapters/vector_store.py` (`KnowledgeBase`).** `SourceService` (D1), `router.load_summary_from_knowledge_base` (D1, source listing) and ingestion/scripts (B3/M1) still import it. I only switched its config reads to `cfg.vectors.*`/`cfg.embeddings.*` and gave it a `_LangChainEmbeddings` shim over `get_embedder()` for LangChain ingestion. Delete it when D1 and B3 no longer use it. `scripts/test_profile_*.py` and `scripts/build_profiles_kb.py` still use the removed `EmbeddingFactory`/legacy settings (M1/B3 to retire).

### Dependencies
Remove once `KnowledgeBase` is gone: `rank-bm25`, `fastembed` (also the reranker model bake in `backend/Dockerfile`: `ARG RERANKER_MODEL`, B4), `langchain-qdrant`, and `numpy` if nothing else uses it. Keep `qdrant-client` (local only; consider an optional dependency group so the Lambda zip excludes it), `httpx`, `boto3`. `langchain-core` stays for `Document` until the chain drops it.
