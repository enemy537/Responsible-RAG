"""Embedding parity check (spec §3).

Reads stored points from Qdrant (HTTP API), re-embeds their ``page_content``
with Ollama ``bge-large`` and reports the cosine between each stored vector and
the fresh one. Exit code 1 when the mean is below the threshold: re-embed the
local KB with the migration (work/migrate/01-reembed-kb.md).

    python scripts/eval/embedding_parity.py [--n 200] [--collection rag_kb_collection]

Needs only the standard library, a running Qdrant (make local-up, or
`docker compose -f local/docker-compose.yml up -d qdrant`) and Ollama.
"""

import argparse
import json
import math
import statistics
import sys
import urllib.request


def post(url: str, body: dict) -> dict:
    req = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.load(resp)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--qdrant", default="http://127.0.0.1:6333")
    ap.add_argument("--ollama", default="http://127.0.0.1:11434")
    ap.add_argument("--collection", default="rag_kb_collection")
    ap.add_argument("--model", default="bge-large")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--threshold", type=float, default=0.99)
    args = ap.parse_args()

    points = post(
        f"{args.qdrant}/collections/{args.collection}/points/scroll",
        {"limit": args.n, "with_payload": True, "with_vector": True},
    )["result"]["points"]
    points = [p for p in points if p["payload"].get("page_content")]
    if not points:
        print("no points with page_content found", file=sys.stderr)
        return 2

    scores = []
    for p in points:
        vec = p["vector"]
        if isinstance(vec, dict):  # hybrid collection: dense is the unnamed "" vector
            vec = vec[""]
        emb = post(
            f"{args.ollama}/api/embed",
            {"model": args.model, "input": p["payload"]["page_content"]},
        )["embeddings"][0]
        scores.append(cosine(vec, emb))

    mean = statistics.fmean(scores)
    print(f"points={len(scores)} dim={len(emb)} mean={mean:.5f} "
          f"min={min(scores):.5f} median={statistics.median(scores):.5f}")
    if mean < args.threshold:
        print(f"FAIL: mean cosine < {args.threshold}; re-embed the local KB (work/migrate/01-reembed-kb.md)")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
