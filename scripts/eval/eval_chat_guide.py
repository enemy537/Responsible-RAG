#!/usr/bin/env python
"""Manual eval runner for the chat guide (not a test).

Builds the real RAGChain from settings and runs a handful of scripted
single-turn messages (meta, smalltalk EN/FR, in-scope questions, an off-topic
one, a vague one). For each message it prints the routed intent, the documents
the retriever returns with their relevance scores, and the final answer.

Requirements: the LLM API key from ``.env`` (Ollama or AWS credentials) and a
running Qdrant with an ingested knowledge base (MongoDB is not needed).

Usage (from the repo root):
    uv run python scripts/eval/eval_chat_guide.py
    uv run python scripts/eval/eval_chat_guide.py --only 3 --only 7
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend", "src"))

MESSAGES: list[tuple[str, str]] = [
    ("meta (EN)", "What can you do?"),
    ("meta (FR)", "que peux-tu faire ?"),
    ("smalltalk (EN)", "Hello!"),
    ("smalltalk (FR)", "merci beaucoup"),
    ("in scope", "What is predictive policing and what are its risks?"),
    ("in scope", "What privacy rights apply to AI systems in Canada?"),
    ("in scope (FR)", "Comment les biais algorithmiques affectent-ils les gens ?"),
    ("off topic", "what's a good lasagna recipe?"),
    ("vague", "tell me about bias"),
    ("greeting + question", "hi, what is facial recognition?"),
]

DEFAULT_PROFILE = "A general adult reader with no technical background."


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run scripted single-turn messages through the real RAGChain "
        "and print intent, retrieved documents with scores, and the answer. "
        "Needs the .env LLM key and a running Qdrant.",
    )
    parser.add_argument(
        "--only", type=int, action="append", metavar="N",
        help="Run only message number N (1-based); repeatable.",
    )
    parser.add_argument("--profile", default=DEFAULT_PROFILE, help="Audience profile text.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    from responsible_rag.rag.router import route_message
    from responsible_rag.config import get_settings
    from responsible_rag.rag.chain import RAGChain

    chain = RAGChain(get_settings())
    selected = [
        (i, label, message)
        for i, (label, message) in enumerate(MESSAGES, start=1)
        if not args.only or i in args.only
    ]

    for i, label, message in selected:
        print("=" * 78)
        print(f"[{i}] {label}: {message!r}")
        route = route_message(message, "", chain._llm)
        intent = route.intent
        print(f"intent: {intent}  search_query: {route.search_query!r}")

        if intent == "question":
            scored = chain._retriever.retrieve_scored(route.search_query)
            print(f"documents retrieved: {len(scored)}")
            for hit in scored:
                title = hit.document.metadata.get("source_title") or hit.document.metadata.get("title")
                print(
                    f"  - relevance={hit.relevance:.3f} dense={hit.dense:.3f} "
                    f"keyword={hit.keyword:.3f}  {title}"
                )
        else:
            print("documents retrieved: 0 (no retrieval for this intent)")

        result = chain.invoke(message, args.profile)
        print(f"intent (chain result): {result.intent}  sources: {len(result.sources)}")
        print("answer:")
        print(result.answer)
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
