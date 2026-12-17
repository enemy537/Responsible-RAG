# Evaluation results (Q1)

Run on 2026-12-16 with `scripts/eval/eval_chat.py` and the 60 questions in `scripts/eval/questions.jsonl`. They are 47 in-scope questions, each with the `source_id`s of the KB documents that answer it, and 13 out-of-scope questions that must be declined. The live Qdrant KB (73 sources, 6,450 chunks) was only read. Hardware: a 24 GB Apple Silicon laptop, Ollama and llama.cpp running natively.

## Retrieval: dense + rerank vs dense only

The old dense + BM25 path is deleted (spec §4.2), so it can't be re-run. The baseline is **dense only** (the same first stage, with no reranker). Both use the app's `Retriever` (floor 0.40, 30 candidates, top 6, rerank minimum 0.01), searching with the question text itself.

| Pipeline | hit@1 | hit@3 | hit@6 | MRR | Out-of-scope questions with no chunks (decline gate) |
|---|---|---|---|---|---|
| dense + rerank (bge-reranker-v2-m3) | 91% | 94% | 98% | 0.930 | 6/13 |
| dense only (baseline) | 91% | 98% | 100% | 0.951 | 0/13 |

Reading it:
- The reranker does **not** improve hit rates on this set. It is slightly worse at k=3 and k=6 (1 to 2 questions). Most questions were written from document titles and topics, which favours dense embeddings, and `hit@k` counts any chunk from an expected source.
- Its value is the **decline gate**: it removes every chunk for 6 of 13 off-topic questions, so those get the deterministic decline text with no LLM call. Dense-only never returns an empty set, so the model has to refuse by itself.
- This supports keeping the reranker for the local deploy (cost: about 0.3 s per query locally). On AWS it is the largest per-turn cost line (spec §9, $0.001 per query), so it is worth re-checking with a larger, human-written question set before locking it in.

## Answers: local models

One pass per model through the real `RAGChain`. The same model routes and answers. Thinking is requested off through the adapter (`reasoning_effort: none`).

| Model | Answered (in scope) | Citation valid (of answered) | Cites an expected source | Decline correct (out of scope) | False decline | p50 s | p95 s | Tokens in / out per turn | $/turn |
|---|---|---|---|---|---|---|---|---|---|
| **qwen3:8b** | 100% | 89% | 85% | 100% | 0% | 17.8 | 24.2 | 1827 / 194 | $0 |
| qwen3:4b | 53% | 96% | 51% | 69% | 2% | 25.9 | 29.5 | 1748 / 1088 | $0 |
| gemma3:4b | 100% | 64% | 55% | 92% | 0% | 6.8 | 9.5 | 1842 / 177 | $0 |

Definitions: *answered* means not declined and not replaced by the safe fallback. *Citation valid* means at least one `[n]` kept and none removed as invalid. *Cites an expected source* means a cited chunk comes from a source that answers the question. *Decline correct* means the retrieval gate declined, or the model refused without citing.

Findings:
- **qwen3:8b** is the only model that is strong on every axis: it always answers, cites an expected source for 85% of in-scope questions, and refuses all 13 off-topic questions. It never used the safe fallback. Seven in-scope turns had no expected citation (in01, in22, in29, in36, in44, in46, in47). Of these, in29 and in46 were also retrieval misses.
- **qwen3:4b** is not usable with the current adapter. Its replies run to about 1,100 output tokens: it writes its reasoning into the answer despite `reasoning_effort: none`. The reply then hits `max_tokens` or the reasoning-leak check and is replaced by the safe fallback for 22 of 47 in-scope questions, and it leaks reasoning on 4 off-topic ones. Its citations are good when it does answer (96%). The cause is a model-tag issue, not a model-quality one, so it would need a non-thinking tag or a larger token cap to be fair.
- **gemma3:4b** is 2.6 times faster than qwen3:8b and always answers, but only 64% of its answers cite a valid chunk and 55% cite an expected source. It tends to answer without `[n]` markers. That is the main risk for a product whose promise is cited answers. It gave one wrong non-decline (smartphone question).

## Answers: cloud models (Bedrock, us-east-2)

**Not run (local-only evaluation by user decision).** No Bedrock call was made, so nothing was billed. The code path exists: `--provider bedrock` (SigV4 through the `bedrock-mantle` endpoint). It refuses to call Bedrock unless `--approve-paid-calls` is passed, and otherwise prints the estimate below.

The estimate uses qwen3:8b's measured tokens (1,827 in / 194 out per turn, router and answer together) at the spec §5 list prices. Reasoning models such as gpt-oss emit extra output tokens, and tokenizers differ, so treat it as a lower bound.

| Model | In / out $ per 1M tokens | Est. $/turn | Est. cost of one pass over the 60 questions |
|---|---|---|---|
| gpt-oss-120b | 0.15 / 0.60 | $0.00039 | $0.02 |
| Qwen3-235B-A22B-2507 | 0.22 / 0.88 | $0.00057 | $0.03 |
| Gemma 4 31B | 0.14 / 0.40 | $0.00033 | $0.02 |

Amazon Rerank adds about $0.06 for 60 queries if the run also uses the Bedrock reranker. The Gemma 4 model id in the script (`google.gemma-4-31b`) is unverified.

## Recommendation

- **Local default: `qwen3:8b`** (it is already the default). It is the only candidate that answers every question, cites an expected source most of the time, and declines all off-topic questions, at about 18 s per turn on this laptop.
- Decision (2026-12-17): `qwen3:8b` is the only local chat model; `qwen3:4b` and `gemma3:4b` were removed, and the `cpu` profile also uses `qwen3:8b`. As tested today it fails more than half the questions.
- `gemma3:4b` is a latency fallback only. Do not make it the default unless citations are enforced in code (for example by retrying once when an answer has no valid `[n]`).
- Keep the reranker locally for its decline gate.

## Guardrail findings from the new tests

Two strict-xfail tests in `backend/tests/test_q1_guardrail_gaps.py` record real gaps. They turn into failures when the gaps are fixed, which is the cue to remove the marker.
- `RAGChain.answer` only catches `LLMTruncated`. When the answer model times out or both models are down, the `LLMError` becomes a generic 500 instead of the safe fallback text that spec §8 describes.
- `guardrails._DELIMITER` only strips `</context>`. Profile or memory text containing `</profile>` or `</memory>` can close its own block.

## Operational finding

`local/models.sh` starts `llama-server` with the default 512-token batch. bge-reranker-v2-m3 then returns HTTP 500 for any query + chunk pair over 512 tokens, and retrieval **silently** degrades to dense order (a warning in the backend log only). Start it with `-b 2048 -ub 2048`. All numbers above were measured with that setting.
