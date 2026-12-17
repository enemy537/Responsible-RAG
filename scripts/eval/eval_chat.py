#!/usr/bin/env python
"""Retrieval and answer evaluation for the chat (spec §3, §5, §8).

Reads ``questions.jsonl`` (in-scope questions with the source ids that answer them,
plus out-of-scope questions that must be declined) and reports:

* **Retrieval** (model-free): hit@k and MRR of the dense + rerank pipeline against a
  dense-only baseline (the old dense + BM25 path no longer exists). Also how often
  each pipeline retrieves nothing for an out-of-scope question (the decline gate).
* **Answers** (per model): citation validity, whether a cited chunk comes from an
  expected source, decline correctness, latency, tokens and cost per turn.

It runs the app's own ``RAGChain`` (router, retrieval, prompts, guardrails), so
the numbers match what a user sees. Qdrant is only read.

Local models (Ollama, free)::

    uv run --project backend python scripts/eval/eval_chat.py --models qwen3:8b

Cloud models (Bedrock) are billed per token, so they only run when you pass
``--approve-paid-calls``. Without it the script prints a cost estimate and stops::

    uv run --project backend python scripts/eval/eval_chat.py --provider bedrock \
        --models openai.gpt-oss-120b qwen.qwen3-235b-a22b-2507
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend" / "src"))

# Native model hosts and the compose services, as seen from the host. Set before
# the settings are read; an explicit environment variable still wins.
for _key, _value in {
    "EMBEDDINGS__BASE_URL": "http://localhost:11434",
    "RERANK__BASE_URL": "http://localhost:8081",
    "VECTORS__QDRANT_HOST": "127.0.0.1",
    "DYNAMODB__ENDPOINT_URL": "http://localhost:8001",
    "AWS_ACCESS_KEY_ID": "local",
    "AWS_SECRET_ACCESS_KEY": "local",
    "AWS_DEFAULT_REGION": "us-east-2",
}.items():
    os.environ.setdefault(_key, _value)

from responsible_rag.adapters.factory import get_embedder, get_reranker, get_vector_store  # noqa: E402
from responsible_rag.adapters.llm import OpenAICompatibleLLM  # noqa: E402
from responsible_rag.config import Settings  # noqa: E402
from responsible_rag.rag.chain import RAGChain  # noqa: E402
from responsible_rag.rag.retrieval import Retriever  # noqa: E402

DEFAULT_PROFILE = "A general adult reader with no technical background."
KS = (1, 3, 6)
#: Spec §5 and §9 prices, USD per 1M tokens (input, output). Local models cost $0.
PRICES = {
    "openai.gpt-oss-120b": (0.15, 0.60),
    "qwen.qwen3-235b-a22b-2507": (0.22, 0.88),
    "google.gemma-4-31b": (0.14, 0.40),  # model id unverified; check the Bedrock catalogue
}
RERANK_USD_PER_QUERY = 0.001  # Amazon Rerank 1.0 (spec §9)
BEDROCK_URL = "https://bedrock-mantle.us-east-2.api.aws/v1"
OLLAMA_URL = "http://localhost:11434/v1"
_REFUSAL = re.compile(
    r"(not|n't|no)\s+(find|have|contain|cover|able|verified)|cannot|can't|unable|outside|"
    r"not covered|general knowledge|knowledge base",
    re.IGNORECASE,
)


# ── data ─────────────────────────────────────────────────────────────────────


def load_questions(path: Path, limit: int | None = None) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if limit:
        in_scope = [r for r in rows if r["type"] == "in_scope"][: limit - limit // 4]
        out = [r for r in rows if r["type"] == "out_of_scope"][: limit // 4]
        rows = in_scope + out
    return rows


# ── retrieval ────────────────────────────────────────────────────────────────


def first_rank(source_ids: list[str], expected: set[str]) -> int | None:
    """1-based position of the first retrieved chunk from an expected source."""
    for position, source_id in enumerate(source_ids, 1):
        if source_id in expected:
            return position
    return None


def retrieval_metrics(ranks: list[int | None]) -> dict:
    n = len(ranks) or 1
    out = {f"hit@{k}": sum(1 for r in ranks if r is not None and r <= k) / n for k in KS}
    out["mrr"] = sum(1 / r for r in ranks if r) / n
    return out


def evaluate_retrieval(settings: Settings, questions: list[dict]) -> dict:
    """Run both pipelines over every question. Returns metrics per pipeline."""
    embedder, store = get_embedder(), get_vector_store()
    pipelines = {
        "dense + rerank": Retriever(embedder, store, get_reranker(), settings),
        "dense only (baseline)": Retriever(embedder, store, None, settings),
    }
    report = {}
    for name, retriever in pipelines.items():
        ranks, empty_out, n_out = [], 0, 0
        for q in questions:
            found = retriever.retrieve_scored(q["question"])
            if q["type"] == "in_scope":
                ids = [str(s.document.metadata.get("source_id", "")) for s in found]
                ranks.append(first_rank(ids, set(q["expected_source_ids"])))
            else:
                n_out += 1
                empty_out += not found
        report[name] = {**retrieval_metrics(ranks), "n": len(ranks), "out_empty": empty_out, "out_n": n_out}
    return report


# ── answers ──────────────────────────────────────────────────────────────────


@dataclass
class Turn:
    id: str
    type: str
    answer: str
    intent: str
    declined: bool
    answered: bool  # not declined, no safe-fallback replacement
    retrieved_hit: bool
    cited: int  # valid citations kept
    cites_expected: bool
    citations_removed: bool
    decline_correct: bool
    latency_s: float
    tokens_in: int
    tokens_out: int
    error: str = ""


def run_turn(chain: RAGChain, q: dict) -> Turn:
    expected = set(q["expected_source_ids"])
    try:
        result = chain.invoke(q["question"], DEFAULT_PROFILE)
    except Exception as exc:  # noqa: BLE001 - a failed turn is a data point
        return Turn(q["id"], q["type"], "", "error", False, False, False, 0, False, False,
                    False, 0.0, 0, 0, error=f"{type(exc).__name__}: {exc}"[:160])
    trace = result.trace
    chunks = trace.retrieved
    cited = [c for c in chunks if c.cited]
    g = trace.guardrails
    declined = bool(g.get("declined"))
    replaced = bool(g.get("output_replaced") or g.get("truncated"))
    refused = declined or (not cited and bool(_REFUSAL.search(result.answer)))
    return Turn(
        id=q["id"], type=q["type"], answer=result.answer, intent=trace.intent,
        declined=declined, answered=not declined and not replaced,
        retrieved_hit=any(c.source_id in expected for c in chunks),
        cited=len(cited), cites_expected=any(c.source_id in expected for c in cited),
        citations_removed=bool(g.get("citations_removed")),
        decline_correct=refused and not replaced,
        latency_s=trace.latency_ms.get("total", 0) / 1000,
        tokens_in=trace.tokens_in, tokens_out=trace.tokens_out,
    )


def cost_usd(model: str, tokens_in: int, tokens_out: int) -> float:
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    return (tokens_in * price_in + tokens_out * price_out) / 1_000_000


def summarise(model: str, turns: list[Turn]) -> dict:
    inside = [t for t in turns if t.type == "in_scope"]
    outside = [t for t in turns if t.type == "out_of_scope"]
    n_in, n_out = len(inside) or 1, len(outside) or 1
    answered = [t for t in inside if t.answered]
    latencies = sorted(t.latency_s for t in turns if not t.error)
    return {
        "model": model,
        "turns": len(turns),
        "errors": sum(1 for t in turns if t.error),
        "answered": len(answered) / n_in,
        # Of the answered in-scope turns: how many cite at least one valid chunk and removed none.
        "citation_valid": sum(1 for t in answered if t.cited and not t.citations_removed) / (len(answered) or 1),
        "cites_expected": sum(1 for t in inside if t.cites_expected) / n_in,
        "decline_correct": sum(1 for t in outside if t.decline_correct) / n_out,
        "false_decline": sum(1 for t in inside if t.declined) / n_in,
        "latency_p50": statistics.median(latencies) if latencies else 0.0,
        "latency_p95": latencies[int(0.95 * (len(latencies) - 1))] if latencies else 0.0,
        "tokens_in": statistics.mean(t.tokens_in for t in turns),
        "tokens_out": statistics.mean(t.tokens_out for t in turns),
        "cost_per_turn": statistics.mean(cost_usd(model, t.tokens_in, t.tokens_out) for t in turns),
    }


def make_chain(settings: Settings, model: str, provider: str) -> RAGChain:
    base_url, api_key = (BEDROCK_URL, "") if provider == "bedrock" else (OLLAMA_URL, "ollama")
    llm_cfg = settings.llm.model_copy(
        update={
            "base_url": base_url, "api_key": api_key, "answer_model": model, "router_model": model,
            "memory_model": model, "fallback_model": "",
            # Local 8B models on a laptop are slower than the cloud budgets.
            "answer_timeout": 180.0, "router_timeout": 60.0,
        }
    )
    model_settings = settings.model_copy(update={"llm": llm_cfg})
    return RAGChain(model_settings, llm=OpenAICompatibleLLM(model_settings))


# ── output ───────────────────────────────────────────────────────────────────


def pct(value: float) -> str:
    return f"{value * 100:.0f}%"


def retrieval_table(report: dict) -> str:
    rows = ["| Pipeline | hit@1 | hit@3 | hit@6 | MRR | Out-of-scope with no chunks |", "|---|---|---|---|---|---|"]
    for name, m in report.items():
        rows.append(
            f"| {name} | {pct(m['hit@1'])} | {pct(m['hit@3'])} | {pct(m['hit@6'])} | {m['mrr']:.3f} "
            f"| {m['out_empty']}/{m['out_n']} |"
        )
    return "\n".join(rows)


def answer_table(summaries: list[dict]) -> str:
    rows = [
        "| Model | Answered | Citation valid | Cites expected source | Decline correct | False decline "
        "| p50 s | p95 s | Tokens in/out | $/turn |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in summaries:
        rows.append(
            f"| {s['model']} | {pct(s['answered'])} | {pct(s['citation_valid'])} | {pct(s['cites_expected'])} "
            f"| {pct(s['decline_correct'])} | {pct(s['false_decline'])} | {s['latency_p50']:.1f} "
            f"| {s['latency_p95']:.1f} | {s['tokens_in']:.0f}/{s['tokens_out']:.0f} | ${s['cost_per_turn']:.5f} |"
        )
    return "\n".join(rows)


def estimate_table(tokens_in: float, tokens_out: float, turns: int, models: list[str]) -> str:
    rows = ["| Model | Run cost for this question set | $/turn |", "|---|---|---|"]
    for model in models:
        per_turn = cost_usd(model, int(tokens_in), int(tokens_out))
        rows.append(f"| {model} | ${per_turn * turns:.3f} | ${per_turn:.5f} |")
    return "\n".join(rows)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--provider", choices=["ollama", "bedrock"], default="ollama")
    p.add_argument("--models", nargs="+", default=["qwen3:8b"])
    p.add_argument("--questions", type=Path, default=HERE / "questions.jsonl")
    p.add_argument("--limit", type=int, help="Use only the first N questions (about 3/4 in scope).")
    p.add_argument("--retrieval-only", action="store_true", help="Skip the answer evaluation.")
    p.add_argument("--out", type=Path, help="Write the raw per-turn results as JSON.")
    p.add_argument("--approve-paid-calls", action="store_true",
                   help="Required to call Bedrock models. They are billed per token.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    questions = load_questions(args.questions, args.limit)
    settings = Settings()
    print(f"{len(questions)} questions ({sum(q['type'] == 'in_scope' for q in questions)} in scope)\n")

    print("## Retrieval\n")
    print(retrieval_table(evaluate_retrieval(settings, questions)), "\n")
    if args.retrieval_only:
        return 0

    if args.provider == "bedrock" and not args.approve_paid_calls:
        print("Bedrock models are billed per token: not run. Pass --approve-paid-calls to run them.")
        print("Estimate at 1,800 tokens in / 300 out per turn:\n")
        print(estimate_table(1800, 300, len(questions), args.models))
        return 0

    summaries, raw = [], {}
    for model in args.models:
        chain = make_chain(settings, model, args.provider)
        turns = []
        for i, q in enumerate(questions, 1):
            turn = run_turn(chain, q)
            turns.append(turn)
            print(f"[{model}] {i}/{len(questions)} {q['id']} {turn.latency_s:.1f}s {turn.error}", flush=True)
        summaries.append(summarise(model, turns))
        raw[model] = [t.__dict__ for t in turns]
    print("\n## Answers\n")
    print(answer_table(summaries))
    if args.out:
        args.out.write_text(json.dumps({"summaries": summaries, "turns": raw}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
