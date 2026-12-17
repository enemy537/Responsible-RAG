"""M1: scripts/migrate/reembed_kb.py with a fake Qdrant, embedder and store."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from responsible_rag.data import schema
from responsible_rag.data.client import get_table
from responsible_rag.data.sources import SourceRepository

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "migrate" / "reembed_kb.py"
_spec = importlib.util.spec_from_file_location("reembed_kb", _PATH)
rk = importlib.util.module_from_spec(_spec)
sys.modules["reembed_kb"] = rk  # dataclasses look the module up
_spec.loader.exec_module(rk)


def point(i, text, sid="s1", vector=None, **meta):
    vec = {"": [0.1, 0.2]} if vector is None else vector  # named dense vector, as in Qdrant
    return SimpleNamespace(
        id=f"p{i}", vector=vec,
        payload={"page_content": text, "metadata": {"source_id": sid, "chunk_index": i, **meta}},
    )


class FakeQdrant:
    def __init__(self, points):
        self.points = points
        self.calls = 0

    def scroll(self, name, *, limit, offset, with_payload, with_vectors):
        start = int(offset or 0)
        self.calls += 1
        end = start + limit
        return self.points[start:end], (str(end) if end < len(self.points) else None)


class FakeEmbedder:
    def __init__(self):
        self.texts = []
        self.fail_once = False

    def embed_documents(self, texts):
        if self.fail_once:
            self.fail_once = False
            raise RuntimeError("throttled")
        self.texts += texts
        return [[1.0, 0.0] for _ in texts]


class FakeStore:
    def __init__(self):
        self.records = {}

    def upsert(self, index, records):
        assert len(records) <= rk.BATCH
        for r in records:
            self.records[(index, r.id)] = r


def points_fixture():
    return [
        point(0, "alpha text", title="T", authors=["A"], source="../storage/uploads/bg_ab12_paper.pdf"),
        point(1, "beta text", url="https://x.org/a"),
        point(2, "   ", sid="s1"),  # blank placeholder
        point(3, "gamma", vector={"": [0.0, 0.0]}),  # zero-vector placeholder
        point(4, "alpha text"),  # duplicate of 0
        point(5, "other source", sid="s2"),
    ]


def make(tmp_path, pts, **kw):
    emb, store = FakeEmbedder(), FakeStore()
    return rk.Migrator(FakeQdrant(pts), embedder=emb, store=store, checkpoint_dir=tmp_path,
                       sleep=lambda s: None, **kw), emb, store


def test_key_is_deterministic_and_per_source():
    assert rk.chunk_key("a", "x") == rk.chunk_key("a", "x")
    assert rk.chunk_key("a", "x") != rk.chunk_key("b", "x")
    assert rk.chunk_key("a", "x") != rk.chunk_key("a", "y")


def test_dry_run_counts_without_writing(tmp_path):
    m, emb, store = make(tmp_path, points_fixture(), dry_run=True)
    s = m.migrate("kb")
    assert (s.read, s.skipped, s.duplicates, s.written) == (6, 2, 1, 3)
    assert emb.texts == [] and store.records == {}
    assert not list(tmp_path.glob("*.json"))
    assert s.tokens == sum(rk.estimate_tokens(t) for t in ("alpha text", "beta text", "other source"))


def test_writes_embedded_records_and_backfills(tmp_path, ddb):
    catalog = SourceRepository(get_table(schema.SOURCES))
    m, emb, store = make(tmp_path, points_fixture(), catalog=catalog)
    results = m.run(["kb"])
    assert sorted(emb.texts) == ["alpha text", "beta text", "other source"]
    assert len(store.records) == 3
    rec = store.records[("kb", rk.chunk_key("s1", "alpha text"))]
    assert rec.vector == [1.0, 0.0] and rec.text == "alpha text"
    assert rec.metadata["source_id"] == "s1" and rec.metadata["title"] == "T"
    row = catalog.get("s1")
    assert row["status"] == "indexed" and row["chunk_count"] == 2 and row["kb"] == "rag"
    assert row["original_filename"] == "paper.pdf" and row["title"] == "T"
    assert catalog.get("s2")["chunk_count"] == 1
    assert m.post_check(results) == []


def test_catalog_only_backfills_without_embedding(tmp_path, ddb):
    catalog = SourceRepository(get_table(schema.SOURCES))
    m, emb, store = make(tmp_path, points_fixture(), catalog=catalog, catalog_only=True)
    results = m.run(["kb"])
    assert emb.texts == [] and store.records == {}
    assert catalog.get("s1")["chunk_count"] == 2 and catalog.get("s2")["chunk_count"] == 1
    assert m.post_check(results) == []


def test_rerun_is_idempotent(tmp_path, ddb):
    catalog = SourceRepository(get_table(schema.SOURCES))
    m, _, store = make(tmp_path, points_fixture(), catalog=catalog)
    m.migrate("kb")
    first = dict(store.records)
    m2, _, _ = make(tmp_path / "other", points_fixture(), catalog=catalog)
    m2.store = store
    m2.migrate("kb")
    assert store.records.keys() == first.keys()
    assert catalog.get("s1")["chunk_count"] == 2


def test_resume_skips_finished_batches(tmp_path, monkeypatch):
    monkeypatch.setattr(rk, "BATCH", 2)
    pts = [point(i, f"text {i}") for i in range(5)]
    m, emb, store = make(tmp_path, pts, catalog=None)
    m._backfill = lambda kb, stats: None
    # Simulate a crash after the first batch by stopping the scroll early.
    first, _ = m.client.scroll("c", limit=2, offset=None, with_payload=True, with_vectors=True)
    stats = rk.Stats()
    m._batch("kb", first, stats)
    stats.offset = "2"
    m._save("kb", stats)

    m2, emb2, store2 = make(tmp_path, pts, resume=True)
    m2._backfill = lambda kb, stats: None
    s = m2.migrate("kb")
    assert emb2.texts == ["text 2", "text 3", "text 4"]
    assert s.written == 5 and s.read == 5


def test_retries_transient_embedder_failure(tmp_path):
    m, emb, store = make(tmp_path, [point(0, "a")])
    m._backfill = lambda kb, stats: None
    emb.fail_once = True
    m.migrate("kb")
    assert len(store.records) == 1


def test_retry_gives_up():
    calls = []

    def boom():
        calls.append(1)
        raise ValueError("x")

    with pytest.raises(ValueError):
        rk.retry(boom, attempts=3, sleep=lambda s: None)
    assert len(calls) == 3


def test_post_check_flags_mismatch(tmp_path, ddb):
    catalog = SourceRepository(get_table(schema.SOURCES))
    m, _, _ = make(tmp_path, points_fixture(), catalog=catalog)
    results = m.run(["kb"])
    catalog.update("s2", {"chunk_count": 9})
    assert len(m.post_check(results)) == 1


def test_summary_cost():
    s = rk.Stats(read=2, written=2, tokens=1_000_000)
    assert "$0.0200" in rk.summary({"kb": s}, "bedrock", False)
    assert "$0.0000" in rk.summary({"kb": s}, "ollama", True)
