Status: done

# Q1 — Tests, guardrail checks, retrieval and model evaluation (no CI)

**Goal:** Prove the new stack is at least as good as the old one, and pick the models with data.
**Spec:** §3, §4.2 (BM25 removal), §5, §8.
**Owns:** `backend/tests/integration/`, `scripts/eval/`, `Makefile` (target `test-integration` only).
**Depends on:** phase 1

## Acceptance criteria
- [x] `make test` runs lint and unit tests; `make test-integration` runs against DynamoDB Local and Qdrant (compose) plus the frontend build. Everything is local; no CI.
- [x] Guardrail tests for:
  - injection strings in documents and in the question
  - control tokens (gpt-oss and Qwen)
  - invalid router JSON
  - LLM timeout and fallback
  - no-context decline
  - invalid citation removal
- [x] `scripts/eval/eval_chat.py`: a fixed question set (≥ 40, including decline cases). It reports:
  - retrieval hit@k and MRR, old dense+BM25 vs new dense+rerank
  - answer groundedness and citation validity per model: gpt-oss-120b, Qwen3-235B, Gemma 4 31B (cloud); qwen3:8b, qwen3:4b, gemma3:4b (local)
  - cost per turn
- [x] The results table is written to `docs/architecture/eval-results.md` with a recommendation.
- [x] Replace `scripts/docker-tests.sh` (it still starts Qdrant/Mongo for tests that no longer exist) with `make test-integration`, or delete it.

## Notes
- **Tests.** `make test` = ruff + pytest (382 passed, 2 strict xfails). `make test-integration` = `backend/tests/integration/` (7 tests: backend HTTP, Qdrant read only, DynamoDB Local under an `itest-<hex>-` prefix that is dropped afterwards; each skips with a reason when its service is down) + `npm run build`. New unit tests: `backend/tests/test_q1_guardrail_gaps.py` (42 tests).
- **Eval.** `scripts/eval/eval_chat.py`, `questions.jsonl` (60 questions: 47 in scope, 13 out of scope). Results and recommendation: `docs/architecture/eval-results.md`. Retrieval baseline is dense-only because the BM25 path is deleted.
- **Cloud models not run** (local-only by user decision; no Bedrock calls were made). The `--provider bedrock` path needs `--approve-paid-calls`. Cost estimates are in the results file.
- **Findings for other owners.** (1) `RAGChain.answer` does not catch `LLMError`, so an unavailable answer model gives a 500 (B1, `chain.py`). (2) `guardrails._DELIMITER` strips only `</context>` (B1). (3) `local/models.sh` needs `-b 2048 -ub 2048` for `llama-server` or reranking fails silently on long chunks (L1). (4) `qwen3:4b` writes its reasoning into the reply despite `reasoning_effort: none`.
- `scripts/docker-tests.sh` is deleted (staged); older task notes that mention it are history and unchanged.
- I started `ollama serve` and `llama-server` on the host because both were down (output in `local/.run/`); they are left running.
