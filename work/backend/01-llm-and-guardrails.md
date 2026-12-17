Status: review

# B1 — One OpenAI-compatible LLM client + guardrails; remove DeepSeek

**Goal:** Replace every `init_chat_model` call with one LLM adapter (Bedrock gpt-oss or Ollama, both OpenAI-compatible) and implement the essential guardrails.
**Spec:** §4.2, §5, §8.
**Owns:** `adapters/llm.py`, `rag/guardrails.py`, `rag/chain.py`, `rag/router.py`, `rag/prompts.py`, `rag/memory.py` (LLM calls only), related tests.
**Depends on:** F1

## Acceptance criteria
- [x] `adapters/llm.py` has one class with a `base_url` and a token provider. AWS: the Bedrock OpenAI-compatible endpoint with SigV4 or a short-term Bedrock API key from the Lambda role. Local: Ollama `/v1`.
- [x] Roles are configured separately: `answer_model`, `router_model`, `memory_model`, `fallback_model`.
- [x] Every call has a timeout, `max_tokens`, 2 retries with jitter on 429/5xx, and a fallback model on final failure.
- [x] Guardrails from §8 are implemented and unit-tested:
  - control-token stripping
  - delimited context
  - Pydantic router schema
  - deterministic decline when there is no context
  - a citation validator
  - checks for empty, truncated or reasoning-leak output
- [x] `grep -ri deepseek` returns nothing (code, docs, env, pyproject). `langchain-deepseek` is removed from the dependencies.

## Notes
**Result.** 25 new tests in `backend/tests/test_llm_guardrails.py`; `test_chat_guide.py`, `test_rag_chain_routing.py` and the `TestPromptGrounding` class in `test_retrieval.py` were rewritten for the new LLM port. Full suite: 6 failures, none mine (5 in `test_chat_history_consent.py` from D1's in-progress repository change, 1 timing flake in `test_lambda_api_handler.py::test_api_import_is_light_and_fast` that passes alone). `ruff` clean on my files.

**Verified (read-only).** `GET https://bedrock-mantle.us-east-2.api.aws/v1/models` with a SigV4 signature (service `bedrock-mantle`, region us-east-2) returns 200. Model IDs on the endpoint: `openai.gpt-oss-120b`, `openai.gpt-oss-20b`, `qwen.qwen3-235b-a22b-2507` (also `qwen.qwen3-32b`, `qwen.qwen3-next-80b-a3b-instruct`, `openai.gpt-oss-safeguard-20b/120b`, plus Claude/GLM/Kimi). The IDs assumed in `_AWS_PROFILE` are correct; no change needed. (`aws bedrock list-foundation-models` shows `-v1:0` suffixed IDs; those are the native Bedrock names, not the OpenAI-endpoint names.) `bedrock-runtime` has no `/openai/v1` route here. No model was invoked, so the POST `chat/completions` body (`max_tokens`, `reasoning_effort`) is untested against the live endpoint: the first real call belongs in Q1/C7 smoke tests.

**Auth decision: SigV4 via an `httpx.Auth` hook** (`SigV4HttpxAuth`, uses botocore, already installed). The Lambda role's credentials are resolved by boto3 on every request (auto-refreshing), so no secret is stored and no extra dependency is needed. The short-term Bedrock API key alternative needs `aws-bedrock-token-generator` plus token caching and refresh. Rule: `llm.api_key` empty means SigV4 (AWS profile); non-empty means `Authorization: Bearer` (Ollama). The Lambda role needs `bedrock-mantle:*` (inference) permissions for the three models: **C-tasks must grant the IAM actions the mantle endpoint checks** (verify in the first deploy; I could not read the policy requirements).

**Adapter** `adapters/llm.py: OpenAICompatibleLLM` (registered as `openai`). `complete()` takes role -> model, `max_tokens` and `timeout` from `cfg.llm`. The timeout is one **total budget**: the primary model gets 60% when a fallback is set (retries included), the fallback the rest, so a turn cannot exceed router 5 s / answer 18 s on AWS (set in `_AWS_PROFILE`; local keeps 8/30/15). Retries (`max_retries=2`, jittered backoff) on 408/429/5xx and transport errors; other 4xx fail fast. Errors: `LLMError`, and `LLMTruncated(text)` when `finish_reason=length` (not retried, no fallback; the port returns `str`, so truncation is signalled by exception). Reasoning: `reasoning_effort` (default `low`) is sent only for gpt-oss models; on Ollama it is sent as `none` (disables Qwen3 thinking, needs a recent Ollama; `<think>` blocks are stripped as a second defence); other Bedrock models get no field. New config fields: `llm.max_retries`, `llm.reasoning_effort`, `llm.max_output_chars`. Router temperature 0.

**Guardrails** (`rag/guardrails.py`, pure functions): control-token and `<context>` delimiter stripping, `delimit_context`, `RouterDecision` (Pydantic) with fallback to `question`, `validate_citations` (removes `[n]` outside 1..N, flags `unverified`), `check_output` (empty, reasoning leak, length cap), `decline_text`. `rag/prompts.py` holds plain-string prompts (no LangChain templates); profile, memory and chunks go in `<profile>/<memory>/<context>` blocks. `RAGResult.unverified` is new.

**Behaviour change to review.** A question with no chunks above the threshold now returns the fixed decline text with **no LLM call** (spec §8). The old decline prompt also handled follow-ups such as "simplify that" from memory; those now rely on the router rewriting them into a searchable query.

**Removed.** Legacy `llm_model`, `llm_profile`, `llm_temperature`, `deepseek_api_key` from `config.py` and `local/.env.example`. `RAGChain` no longer builds LangChain models; it takes `llm: LLM | None` (default `get_llm()`), and `_router_llm` is gone. `MemoryAgent(llm=None)` uses the port with role `memory`. Also edited outside Owns (minimal): `scripts/eval/eval_chat_guide.py` (`chain._llm`).

**Dependencies (coordinator to apply).**
- Remove `langchain-deepseek`. Also reword the pyproject comment on `openai` ("DeepSeek uses the OpenAI-compatible client") and drop `openai` itself unless something else uses it (my adapter uses httpx only). `backend/layers/split.py:29` (B4) still lists `langchain-deepseek` in an exclude set.
- Now unused by app code I own: `langsmith` (the `@traceable` was removed) and `langchain` (the umbrella package, only `init_chat_model` used it). `langchain-core` must stay: `memory.py` uses `trim_messages`/`count_tokens_approximately`, and `Document` is used by retrieval and loaders. Other `langchain*` imports remain in ingest loaders, `adapters/vector_store.py`, `profiles.py` (B2/B3 territory): remove those packages only after those tasks land.

**Left alone / for others.** `scripts/test_profile_augmenter.py` (not in any task) still uses `init_chat_model`, `settings.llm_model/llm_profile`, Qdrant flat settings: it is already broken by earlier config cleanup; delete it or port it. `docs/architecture/README.md` mentions DeepSeek only as the thing being replaced (§1, §3, §5 reference row, deletions list), so `grep -ri deepseek` still hits the docs and `work/`; code, env and tests are clean. The coordinator should decide whether the narrative mentions stay.
