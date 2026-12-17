#!/usr/bin/env python3
"""Re-embed the Qdrant knowledge bases into the target embedder and vector store.

Reads every point of the source Qdrant collections (LangChain layout
``{page_content, metadata{...}}``), skips placeholders, embeds the text with the
configured Embedder, upserts through the VectorStore port and backfills the
``sources`` catalogue (one item per ``source_id``, status ``indexed``). Raw files
are not stored; only the reference fields found in the payload.

Run from ``backend/`` so ``responsible_rag`` is importable (see README.md)::

    uv run python ../scripts/migrate/reembed_kb.py --dry-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import os
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("reembed_kb")

# Logical index -> source Qdrant collection and catalogue ``kb`` value.
SOURCE_COLLECTIONS = {"kb": "rag_kb_collection", "profiles": "rag_profiles_collection"}
KB_VALUE = {"kb": "rag", "profiles": "profiles"}

BATCH = 500  # S3 Vectors put_vectors accepts at most 500 vectors per call
EMBED_CHUNK = 64
USD_PER_M_TOKENS = {"bedrock": 0.02}  # Titan Text Embeddings v2

# Payload fields kept as vector metadata (citations); everything else lives in `sources`.
VECTOR_FIELDS = (
    "title", "source_type", "authors", "publication_date", "publisher",
    "url", "doi", "language", "domain", "year",
)
# Payload fields copied into the catalogue item.
CATALOG_FIELDS = (
    "title", "source_type", "authors", "publication_date", "publisher", "url", "doi",
    "language", "description", "tags", "content_sensitivity", "internal_notes",
    "domain", "year", "ingested_at",
)


def chunk_key(source_id: str, text: str) -> str:
    """Deterministic vector key: re-runs and identical chunks collapse to one vector."""
    return f"{source_id}-{hashlib.sha256(text.encode()).hexdigest()[:16]}"


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def retry(fn: Callable[[], Any], *, attempts: int = 5, base: float = 1.0,
          sleep: Callable[[float], None] = time.sleep) -> Any:
    for n in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - any transient AWS/HTTP failure
            if n == attempts - 1:
                raise
            delay = base * 2**n
            log.warning("retry %d/%d in %.1fs: %s", n + 1, attempts - 1, delay, exc)
            sleep(delay)


def dense_vector(raw: Any) -> list[float] | None:
    """Qdrant returns a list, or a dict of named vectors (dense one is named '')."""
    if isinstance(raw, dict):
        raw = raw.get("") or next((v for v in raw.values() if isinstance(v, list)), None)
    return list(raw) if raw else None


def is_placeholder(text: str, vector: list[float] | None) -> bool:
    return not text.strip() or not vector or not any(vector)


def original_filename(meta: dict[str, Any]) -> str:
    name = meta.get("filename") or ""
    if not name:
        src = str(meta.get("source") or "")
        if src and not src.startswith(("http://", "https://")):
            name = re.sub(r"^bg_[0-9a-f]+_", "", re.split(r"[\\/]", src)[-1])
    return name


def vector_metadata(meta: dict[str, Any], source_id: str, index: int | None) -> dict[str, Any]:
    out = {k: meta[k] for k in VECTOR_FIELDS if meta.get(k) not in (None, "", [])}
    out["source_id"] = source_id
    if index is not None:
        out["chunk_index"] = index
    return out


def catalog_item(meta: dict[str, Any], source_id: str, kb: str, chunks: int) -> dict[str, Any]:
    item = {k: meta[k] for k in CATALOG_FIELDS if meta.get(k) not in (None, "")}
    item.update(
        source_id=source_id, kb=KB_VALUE[kb], status="indexed", chunk_count=chunks,
        error_message="",
    )
    if name := original_filename(meta):
        item["original_filename"] = name
    item.setdefault("ingested_at", datetime.now(UTC).isoformat())
    return item


@dataclass
class Stats:
    read: int = 0
    skipped: int = 0  # placeholders
    duplicates: int = 0  # same source + same text already handled
    written: int = 0
    tokens: int = 0
    sources: dict[str, dict[str, Any]] = field(default_factory=dict)  # sid -> {meta, chunks}
    seen: set[str] = field(default_factory=set)
    offset: str | None = None
    done: bool = False

    def dump(self) -> dict[str, Any]:
        d = {k: getattr(self, k) for k in ("read", "skipped", "duplicates", "written", "tokens",
                                           "sources", "offset", "done")}
        return d | {"seen": sorted(self.seen)}

    @classmethod
    def load(cls, data: dict[str, Any]) -> Stats:
        return cls(**{**data, "seen": set(data.get("seen", []))})


class Migrator:
    def __init__(self, client: Any, *, embedder: Any = None, store: Any = None,
                 catalog: Any = None, checkpoint_dir: Path, dry_run: bool = False,
                 catalog_only: bool = False,
                 resume: bool = False, sleep: Callable[[float], None] = time.sleep,
                 qdrant_collections: dict[str, str] | None = None) -> None:
        self.catalog_only = catalog_only
        self.client, self.embedder, self.store, self.catalog = client, embedder, store, catalog
        self.dir, self.dry_run, self.resume, self.sleep = checkpoint_dir, dry_run, resume, sleep
        self.collections = qdrant_collections or SOURCE_COLLECTIONS
        self.dir.mkdir(parents=True, exist_ok=True)

    # checkpoint -----------------------------------------------------------------
    def _ckpt(self, kb: str) -> Path:
        return self.dir / f"reembed_{kb}.json"

    def _load(self, kb: str) -> Stats:
        path = self._ckpt(kb)
        if self.resume and path.exists():
            return Stats.load(json.loads(path.read_text()))
        return Stats()

    def _save(self, kb: str, stats: Stats) -> None:
        if self.dry_run:
            return
        tmp = self._ckpt(kb).with_suffix(".tmp")
        tmp.write_text(json.dumps(stats.dump()))
        tmp.replace(self._ckpt(kb))

    # core -----------------------------------------------------------------------
    def run(self, kbs: list[str]) -> dict[str, Stats]:
        return {kb: self.migrate(kb) for kb in kbs}

    def migrate(self, kb: str) -> Stats:
        stats = self._load(kb)
        if stats.done:
            log.info("%s: already complete (checkpoint)", kb)
            return stats
        name = self.collections[kb]
        offset = stats.offset
        while True:
            points, offset = self.client.scroll(
                name, limit=BATCH, offset=offset, with_payload=True, with_vectors=True)
            if not points:
                break
            self._batch(kb, points, stats)
            stats.offset = str(offset) if offset is not None else None
            self._save(kb, stats)
            log.info("%s: read=%d skipped=%d written=%d", kb, stats.read, stats.skipped,
                     stats.written)
            if offset is None:
                break
        stats.done = True
        if not self.dry_run:
            self._backfill(kb, stats)
        self._save(kb, stats)
        return stats

    def _batch(self, kb: str, points: list[Any], stats: Stats) -> None:
        fresh: list[tuple[str, str, dict[str, Any]]] = []  # key, text, metadata
        for p in points:
            stats.read += 1
            payload = p.payload or {}
            text = payload.get("page_content") or ""
            meta = payload.get("metadata") or {}
            sid = meta.get("source_id") or ""
            if is_placeholder(text, dense_vector(p.vector)) or not sid:
                stats.skipped += 1
                continue
            key = chunk_key(sid, text)
            if key in stats.seen:
                stats.duplicates += 1
                continue
            stats.seen.add(key)
            entry = stats.sources.setdefault(sid, {"meta": meta, "chunks": 0})
            entry["chunks"] += 1
            stats.tokens += estimate_tokens(text)
            fresh.append((key, text, vector_metadata(meta, sid, meta.get("chunk_index"))))
        stats.written += len(fresh)
        if self.dry_run or self.catalog_only or not fresh:
            return
        from responsible_rag.adapters.ports import VectorRecord

        vectors: list[list[float]] = []
        for i in range(0, len(fresh), EMBED_CHUNK):
            texts = [t for _, t, _ in fresh[i : i + EMBED_CHUNK]]
            vectors += retry(lambda texts=texts: self.embedder.embed_documents(texts),
                             sleep=self.sleep)
        records = [VectorRecord(id=k, vector=v, text=t, metadata=m)
                   for (k, t, m), v in zip(fresh, vectors, strict=True)]
        retry(lambda: self.store.upsert(kb, records), sleep=self.sleep)

    def _backfill(self, kb: str, stats: Stats) -> None:
        for sid, entry in stats.sources.items():
            item = catalog_item(entry["meta"], sid, kb, entry["chunks"])
            if self.catalog.get(sid):
                fields = {k: v for k, v in item.items() if k != "source_id"}
                retry(lambda s=sid, f=fields: self.catalog.update(s, f), sleep=self.sleep)
            else:
                retry(lambda i=item: self.catalog.create(i), sleep=self.sleep)

    def post_check(self, results: dict[str, Stats]) -> list[str]:
        """Compare chunk counts per source between this run and the catalogue."""
        problems = []
        for kb, stats in results.items():
            for sid, entry in stats.sources.items():
                row = self.catalog.get(sid)
                got = row.get("chunk_count") if row else None
                if got != entry["chunks"]:
                    problems.append(f"{kb}/{sid}: expected {entry['chunks']} chunks, catalogue has {got}")
        return problems


def summary(results: dict[str, Stats], embedder_name: str, dry_run: bool) -> str:
    rate = USD_PER_M_TOKENS.get(embedder_name, 0.0)
    lines = [f"{'DRY RUN ' if dry_run else ''}summary (embedder={embedder_name})"]
    total_tokens = 0
    for kb, s in results.items():
        total_tokens += s.tokens
        lines.append(f"  {kb}: read={s.read} skipped(placeholder)={s.skipped} "
                     f"duplicates={s.duplicates} {'would write' if dry_run else 'written'}="
                     f"{s.written} sources={len(s.sources)} tokens~{s.tokens}")
    lines.append(f"  total tokens~{total_tokens}  estimated cost ${total_tokens * rate / 1e6:.4f} "
                 f"(@ ${rate}/M tokens)")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--source", choices=["qdrant"], default="qdrant")
    p.add_argument("--target", choices=["s3vectors", "qdrant"], default="s3vectors")
    p.add_argument("--embedder", choices=["bedrock", "ollama"], default="bedrock")
    p.add_argument("--collections", default="kb,profiles", help="comma list of: kb, profiles")
    p.add_argument("--qdrant-url", default="http://127.0.0.1:6333", help="SOURCE Qdrant")
    p.add_argument("--checkpoint-dir", default="/tmp/reembed-kb")
    p.add_argument("--dry-run", action="store_true", help="read and count only, no writes")
    p.add_argument("--catalog-only", action="store_true",
                   help="only backfill the sources catalogue (no embedding, no vector writes); "
                        "for a local stack whose Qdrant already holds the KB")
    p.add_argument("--resume", action="store_true", help="continue from the checkpoint")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    kbs = [k.strip() for k in args.collections.split(",") if k.strip()]
    if unknown := set(kbs) - set(SOURCE_COLLECTIONS):
        print(f"Unknown collections: {sorted(unknown)}", file=sys.stderr)
        return 2

    from qdrant_client import QdrantClient

    client = QdrantClient(url=args.qdrant_url, timeout=120, check_compatibility=False)
    embedder = store = catalog = None
    if not args.dry_run:
        os.environ["EMBEDDINGS__PROVIDER"] = args.embedder
        os.environ["VECTORS__PROVIDER"] = args.target
        from responsible_rag.adapters.factory import get_embedder, get_vector_store
        from responsible_rag.config import get_settings
        from responsible_rag.data import schema
        from responsible_rag.data.client import get_table
        from responsible_rag.data.sources import SourceRepository

        cfg = get_settings()
        if args.target == "qdrant" and not args.catalog_only:
            src = args.qdrant_url.split("//")[-1].rstrip("/")
            if src == f"{cfg.vectors.qdrant_host}:{cfg.vectors.qdrant_port}":
                print("Target Qdrant is the same server as the source; use a different one.",
                      file=sys.stderr)
                return 2
        if not args.catalog_only:
            embedder, store = get_embedder(), get_vector_store()
        catalog = SourceRepository(get_table(schema.SOURCES))

    migrator = Migrator(client, embedder=embedder, store=store, catalog=catalog,
                        checkpoint_dir=Path(args.checkpoint_dir), dry_run=args.dry_run,
                        resume=args.resume, catalog_only=args.catalog_only)
    results = migrator.run(kbs)
    print(summary(results, args.embedder, args.dry_run))
    if not args.dry_run:
        problems = migrator.post_check(results)
        print("post-check: " + ("OK, chunk counts match per source" if not problems else ""))
        for line in problems:
            print("  MISMATCH " + line)
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
