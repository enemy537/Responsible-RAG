# scripts/eval/

Evaluation scripts and question sets. Results and the model recommendation: [docs/architecture/eval-results.md](../../docs/architecture/eval-results.md).

| File | Purpose |
|---|---|
| `eval_chat.py` | Retrieval hit@k / MRR (dense + rerank vs a dense-only baseline) and per-model answer quality, latency, tokens and cost |
| `questions.jsonl` | 60 questions: 47 in scope (each with the `source_id`s of the KB documents that answer it) and 13 out of scope (must be declined) |
| `eval_chat_guide.py` | Manual runner that prints routing, retrieved chunks and the answer for a few scripted messages |
| `embedding_parity.py` | Compares embedders (M1) |

## Run

Needs the local stack's services (Qdrant, DynamoDB Local) and the native model hosts (Ollama, the reranker). Qdrant is only read.

```bash
uv run --project backend --group local python scripts/eval/eval_chat.py --retrieval-only
uv run --project backend --group local python scripts/eval/eval_chat.py \
    --models qwen3:8b --out /tmp/eval.json     # about 25 min
```

Cloud models (`--provider bedrock`) are billed per token. Without `--approve-paid-calls` the script only prints a cost estimate.

Run the reranker with `-b 2048 -ub 2048`; with llama.cpp's default 512-token batch it rejects long chunk pairs (HTTP 500) and retrieval silently falls back to dense order.

Task: [work/qa/01-tests-and-eval.md](../../work/qa/01-tests-and-eval.md).
