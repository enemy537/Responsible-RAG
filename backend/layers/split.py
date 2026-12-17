#!/usr/bin/env python3
"""Split the locked dependency set into the three Lambda layers.

Reads `uv export` output (with "# via" annotations) from stdin or a file and
writes layers/deps-{core,api,ingest}.txt. The split follows import usage:

  deps-core    shared by every function (boto3, pydantic, httpx, langchain-core, ...)
  deps-api     only the API function (fastapi, mangum, auth libs, ...)
  deps-ingest  only the ingest function (pymupdf, bs4, lxml, chunkers, ...)

A package goes to core if a core seed needs it or if both api and ingest need
it. The input is the export without the `local` group, so uvicorn and qdrant-client never
appear. A top-level dependency that is not a seed makes the script fail, so a new dependency forces an explicit decision here.
"""
import re
import sys
from pathlib import Path

CORE = {"boto3", "pydantic", "pydantic-settings", "httpx", "langchain-core", "python-dotenv"}
API = {"fastapi", "mangum", "pyjwt", "bcrypt", "google-auth", "authlib", "python-multipart",
       "email-validator"}
INGEST = {"pymupdf", "beautifulsoup4", "lxml", "langchain-text-splitters"}

# No cp313 aarch64 wheel exists; only SQLAlchemy's asyncio extension needs it, which we do not use.
SKIP = {"greenlet"}

norm = lambda n: re.sub(r"[-_.]+", "-", n.lower())  # noqa: E731


def parse(text):
    pins, via, cur = {}, {}, None
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)(\[[^\]]*\])?==(\S+)", line)
        if m:
            cur = norm(m.group(1))
            pins[cur] = line.split(";")[0].strip()
            via[cur] = set()
        elif cur and line.strip().startswith("#"):
            # "# via a" or the continuation lines "#   a" of a multi-line "# via"
            body = line.strip().lstrip("#").strip()
            body = body[3:] if body.startswith("via") else body
            via[cur].update(norm(t) for t in re.split(r"[,\s]+", body) if t)
    return pins, via


def closure(seeds, pins, via):
    """Packages needed by `seeds`: walk the reverse 'via' edges downwards."""
    deps = {p: set() for p in pins}
    for pkg, parents in via.items():
        for parent in parents:
            if parent in deps:
                deps[parent].add(pkg)
    seen, stack = set(), [s for s in seeds if s in pins]
    while stack:
        p = stack.pop()
        if p not in seen:
            seen.add(p)
            stack.extend(deps[p])
    return seen


def main():
    text = Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else sys.stdin.read()
    out_dir = Path(__file__).parent
    pins, via = parse(text)
    top = {p for p, v in via.items() if "rag-chatbot" in v}
    unknown = top - CORE - API - INGEST
    if unknown:
        sys.exit(f"split.py: assign these new top-level deps to a layer: {sorted(unknown)}")
    core_r, api_r, ing_r = (closure(s, pins, via) for s in (CORE, API, INGEST))
    core = core_r | (api_r & ing_r)
    api, ing = api_r - core, ing_r - core
    for name, group in (("core", core), ("api", api), ("ingest", ing)):
        lines = sorted(pins[p] for p in group if p not in SKIP)
        (out_dir / f"deps-{name}.txt").write_text("\n".join(lines) + "\n")
        print(f"deps-{name}: {len(lines)} packages")


if __name__ == "__main__":
    main()
