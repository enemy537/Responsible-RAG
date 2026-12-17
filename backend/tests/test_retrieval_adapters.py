"""B2: embedder, vector store, reranker adapters, the retriever and the profile prompt."""

import io
import json
import math

import boto3
import httpx
import pytest
from moto import mock_aws
from qdrant_client import QdrantClient

from responsible_rag.adapters.embeddings import EmbeddingValidationError
from responsible_rag.adapters.embeddings.bedrock import TitanEmbedder
from responsible_rag.adapters.embeddings.ollama import OllamaEmbedder
from responsible_rag.adapters.ports import RerankResult, VectorHit, VectorRecord
from responsible_rag.adapters.rerank.bedrock import BedrockReranker
from responsible_rag.adapters.rerank.llamacpp import LlamaCppReranker
from responsible_rag.adapters.vectors.qdrant import QdrantVectorStore
from responsible_rag.adapters.vectors.s3vectors import S3VectorStore
from responsible_rag.config import Settings
from responsible_rag.rag.profiles import (
    STANDARD_PROFILE,
    ProfileAugmenter,
    build_profile_prompt,
)
from responsible_rag.rag.retrieval import Retriever


def cfg(**env) -> Settings:
    return Settings(_env_file=None, **env)


def vec(*xs: float) -> list[float]:
    n = math.sqrt(sum(x * x for x in xs))
    return [x / n for x in xs]


# ── embedders ────────────────────────────────────────────────────────────────


def ollama(handler, dim=3) -> OllamaEmbedder:
    client = httpx.Client(base_url="http://x", transport=httpx.MockTransport(handler))
    return OllamaEmbedder(cfg(embeddings={"dimension": dim}), client=client)


def test_ollama_batches_and_replaces_blank_text():
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        return httpx.Response(200, json={"embeddings": [[1.0, 0.0, 0.0]] * len(body["input"])})

    out = ollama(handler).embed_documents(["a", " "] + ["b"] * 40)
    assert len(out) == 42
    assert [len(b["input"]) for b in seen] == [32, 10]
    assert seen[0]["model"] == "bge-large" and seen[0]["input"][1] == "."


def test_ollama_rejects_wrong_dimension_and_zero_vectors():
    bad_dim = ollama(lambda r: httpx.Response(200, json={"embeddings": [[1.0, 0.0]]}))
    with pytest.raises(EmbeddingValidationError):
        bad_dim.embed_query("q")
    zero = ollama(lambda r: httpx.Response(200, json={"embeddings": [[0.0, 0.0, 0.0]]}))
    with pytest.raises(EmbeddingValidationError):
        zero.embed_query("q")


class FakeBedrockRuntime:
    def __init__(self, dim=4):
        self.calls = []
        self.dim = dim

    def invoke_model(self, **kw):
        self.calls.append(kw)
        body = json.loads(kw["body"])
        v = [1.0] + [0.0] * (self.dim - 1)
        return {"body": io.BytesIO(json.dumps({"embedding": v, "echo": body["inputText"]}).encode())}


def test_titan_requests_normalized_1024_by_default_and_keeps_order():
    client = FakeBedrockRuntime(dim=1024)
    out = TitanEmbedder(cfg(app_env="aws"), client=client).embed_documents(["a", "b", ""])
    assert len(out) == 3 and len(out[0]) == 1024
    body = json.loads(client.calls[0]["body"])
    assert body["normalize"] is True and body["dimensions"] == 1024
    assert client.calls[0]["modelId"] == "amazon.titan-embed-text-v2:0"
    assert "." in [json.loads(c["body"])["inputText"] for c in client.calls]


# ── rerankers ────────────────────────────────────────────────────────────────


def llama(results) -> LlamaCppReranker:
    def handler(request):
        assert request.url.path == "/v1/rerank"
        return httpx.Response(200, json={"results": results})

    client = httpx.Client(base_url="http://x", transport=httpx.MockTransport(handler))
    return LlamaCppReranker(cfg(), client=client)


def test_llamacpp_orders_by_score_and_truncates():
    out = llama([{"index": 0, "relevance_score": -3.0}, {"index": 1, "relevance_score": 0.0}]).rerank(
        "q", ["a", "b"], 1
    )
    assert out == [RerankResult(index=1, score=0.5)]  # logits always go through a sigmoid


def test_llamacpp_squashes_raw_logits():
    out = llama([{"index": 0, "relevance_score": -4.0}, {"index": 1, "relevance_score": 3.0}]).rerank(
        "q", ["a", "b"], 2
    )
    assert out[0].index == 1 and 0.9 < out[0].score < 1 and 0 < out[1].score < 0.05


class FakeAgentRuntime:
    def __init__(self):
        self.kwargs = None

    def rerank(self, **kw):
        self.kwargs = kw
        return {"results": [{"index": 2, "relevanceScore": 0.8}, {"index": 0, "relevanceScore": 0.3}]}


def test_bedrock_reranker_uses_the_rerank_region_model_arn():
    client = FakeAgentRuntime()
    out = BedrockReranker(cfg(app_env="aws"), client=client).rerank("q", ["a", "b", "c"], 5)
    assert out == [RerankResult(2, 0.8), RerankResult(0, 0.3)]
    conf = client.kwargs["rerankingConfiguration"]["bedrockRerankingConfiguration"]
    assert conf["modelConfiguration"]["modelArn"] == (
        "arn:aws:bedrock:us-west-2::foundation-model/amazon.rerank-v1:0"
    )
    assert conf["numberOfResults"] == 3
    assert len(client.kwargs["sources"]) == 3


# ── Qdrant (in-memory client) ────────────────────────────────────────────────


@pytest.fixture
def qdrant():
    return QdrantVectorStore(cfg(embeddings={"dimension": 3}), client=QdrantClient(":memory:"))


def records():
    return [
        VectorRecord("a", vec(1, 0, 0), "alpha", {"source_id": "s1", "title": "One"}),
        VectorRecord("b", vec(0, 1, 0), "beta", {"source_id": "s2"}),
        VectorRecord("c", vec(1, 1, 0), "gamma", {"source_id": "s1"}),
    ]


def test_qdrant_roundtrip_uses_langchain_payload_layout(qdrant):
    qdrant.upsert("kb", records())
    hits = qdrant.search("kb", vec(1, 0, 0), 2)
    assert [h.text for h in hits] == ["alpha", "gamma"]
    assert hits[0].score == pytest.approx(1.0) and hits[0].metadata["title"] == "One"
    raw = qdrant._client.scroll("rag_kb_collection", limit=1, with_payload=True)[0][0]
    assert set(raw.payload) == {"page_content", "metadata"}


def test_qdrant_filter_delete_and_missing_collection(qdrant):
    assert qdrant.search("profiles", vec(1, 0, 0), 3) == []
    qdrant.upsert("kb", records())
    assert {h.text for h in qdrant.search("kb", vec(1, 1, 0), 5, {"source_id": "s1"})} == {"alpha", "gamma"}
    qdrant.delete_by_source("kb", "s1")
    assert [h.text for h in qdrant.search("kb", vec(1, 1, 0), 5)] == ["beta"]


def test_qdrant_rejects_unknown_index(qdrant):
    with pytest.raises(ValueError):
        qdrant.search("nope", vec(1, 0, 0), 1)


# ── S3 Vectors (moto for storage; query is stubbed, moto does not implement it) ──


@pytest.fixture
def s3v(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with mock_aws():
        client = boto3.client("s3vectors", region_name="us-east-2")
        client.create_vector_bucket(vectorBucketName="bkt")
        client.create_index(
            vectorBucketName="bkt",
            indexName="kb-chunks",
            dataType="float32",
            dimension=3,
            distanceMetric="cosine",
            metadataConfiguration={"nonFilterableMetadataKeys": ["chunk_text"]},
        )
        yield S3VectorStore(cfg(app_env="aws", vectors={"s3vectors_bucket": "bkt"}), client=client)


def test_s3vectors_upsert_stores_text_in_metadata_and_deletes_by_source(s3v):
    s3v.upsert("kb", records() + [VectorRecord("d", vec(0, 0, 1), "delta", {"source_id": "s3", "x": None})])
    listed = s3v._client.list_vectors(vectorBucketName="bkt", indexName="kb-chunks", returnMetadata=True)
    by_key = {v["key"]: v["metadata"] for v in listed["vectors"]}
    assert by_key["a"] == {"source_id": "s1", "title": "One", "chunk_text": "alpha"}
    assert "x" not in by_key["d"]
    s3v.delete_by_source("kb", "s1")
    listed = s3v._client.list_vectors(vectorBucketName="bkt", indexName="kb-chunks")
    assert sorted(v["key"] for v in listed["vectors"]) == ["b", "d"]


def test_s3vectors_search_maps_distance_to_similarity_and_builds_filters():
    class Stub:
        def query_vectors(self, **kw):
            self.kw = kw
            return {
                "vectors": [
                    {"key": "a", "distance": 0.25, "metadata": {"source_id": "s1", "chunk_text": "alpha"}}
                ]
            }

    stub = Stub()
    store = S3VectorStore(cfg(app_env="aws", vectors={"s3vectors_bucket": "bkt"}), client=stub)
    (hit,) = store.search("profiles", [1.0, 0.0], 7, {"source_id": "s1", "lang": "en"})
    assert hit == VectorHit("a", 0.75, "alpha", {"source_id": "s1"})
    assert stub.kw["indexName"] == "profiles-chunks" and stub.kw["topK"] == 7
    assert stub.kw["filter"] == {"$and": [{"source_id": {"$eq": "s1"}}, {"lang": {"$eq": "en"}}]}
    store.search("kb", [1.0], 1, {"source_id": "s1"})
    assert stub.kw["filter"] == {"source_id": {"$eq": "s1"}}


# ── retriever ────────────────────────────────────────────────────────────────


class FakeEmbedder:
    dimension = 3

    def embed_query(self, text):
        return [1.0, 0.0, 0.0]

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]


class FakeStore:
    def __init__(self, hits):
        self.hits, self.calls = hits, []

    def search(self, index, vector, k, filter=None):
        self.calls.append((index, k))
        return self.hits


class FakeReranker:
    def __init__(self, results=None, error=None):
        self.results, self.error, self.docs = results, error, None

    def rerank(self, query, docs, top_n):
        self.docs = docs
        if self.error:
            raise self.error
        return self.results


def hit(i, score, text=None):
    return VectorHit(i, score, f"text {i}" if text is None else text, {"source_id": f"s{i}"})


def retriever(hits, reranker, **settings):
    return Retriever(FakeEmbedder(), FakeStore(hits), reranker, cfg(**settings))


def test_retriever_asks_for_15_candidates_floors_then_reranks():
    store = FakeStore([hit("a", 0.9), hit("b", 0.2), hit("c", 0.6), hit("blank", 0.9, " ")])
    rr = FakeReranker([RerankResult(1, 0.7), RerankResult(0, 0.5), RerankResult(1, 0.001)])
    r = Retriever(FakeEmbedder(), store, rr, cfg())
    docs = r.retrieve("q")
    assert store.calls == [("kb", 15)]
    assert rr.docs == ["text a", "text c"]  # below-floor and blank dropped
    assert [d.id for d in docs] == ["c", "a"]  # rerank order; score 0.001 < min_score
    assert docs[0].metadata == {"source_id": "sc"} and docs[0].page_content == "text c"


def test_retriever_caps_at_top_n():
    hits = [hit(str(i), 0.9) for i in range(10)]
    rr = FakeReranker([RerankResult(i, 0.9 - i / 100) for i in range(10)])
    assert len(retriever(hits, rr, rerank={"top_n": 4}).retrieve("q")) == 4


def test_retriever_degrades_to_first_stage_when_reranker_fails():
    hits = [hit(str(i), 0.9 - i / 100) for i in range(10)]
    docs = retriever(hits, FakeReranker(error=RuntimeError("down"))).retrieve("q")
    assert [d.id for d in docs] == ["0", "1", "2", "3", "4", "5"]


def test_retriever_without_reranker_and_with_nothing_relevant():
    assert [d.id for d in retriever([hit("a", 0.9)], None).retrieve("q")] == ["a"]
    rr = FakeReranker([])
    assert retriever([hit("a", 0.1)], rr).retrieve("q") == []
    assert rr.docs is None  # reranker not called without candidates


# ── profile prompt ───────────────────────────────────────────────────────────


def test_build_profile_prompt_is_pure_and_standard_without_evidence():
    prompt = build_profile_prompt({"age_group": "Youth (under 18)", "gender": ""})
    assert "Age group: Youth (under 18)" in prompt
    assert STANDARD_PROFILE["gender"] in prompt
    assert "RETRIEVED CONTEXT" not in prompt and "Research-backed" not in prompt
    assert build_profile_prompt({"age_group": "Youth (under 18)"}) == build_profile_prompt(
        {"age_group": "Youth (under 18)"}
    )


def test_build_profile_prompt_enriches_only_non_default_fields():
    asked = []

    def search(field, query):
        asked.append(field)
        return f"evidence for {field}"

    prompt = build_profile_prompt({"age_group": "Senior (65+ years)"}, evidence_search=search)
    assert asked == ["age_group"]
    assert "Background research on 'Senior (65+ years)'" in prompt
    assert prompt.index("never patronising") < prompt.index("evidence for age_group")
    assert "RETRIEVED CONTEXT" in build_profile_prompt(None, user_query="hi")


def test_each_profile_value_gets_its_own_concrete_rule():
    low = build_profile_prompt({"education_level": "No formal education"})
    expert = build_profile_prompt({"education_level": "Doctoral degree"})
    assert "grade 6 reading level" in low and "grade 6" not in expert
    assert "Write for an expert" in expert


def test_profile_language_only_glosses_key_terms():
    spanish = build_profile_prompt({"primary_language": "Spanish"})
    assert "Answer in English, or in the language the user writes in" in spanish
    assert "add the Spanish word for a key term" in spanish
    assert "Answer in English" not in build_profile_prompt({"primary_language": "English"})


def test_disability_rules_combine_every_listed_need():
    prompt = build_profile_prompt({"disability_status": "Visual, Cognitive"})
    assert "screen readers" in prompt and "One idea per sentence" in prompt


def test_augmenter_searches_profiles_index_and_tracks_titles():
    store = FakeStore(
        [
            VectorHit("1", 0.9, "Guidance A", {"source_id": "p1", "title": "Paper A"}),
            VectorHit("2", 0.8, "Dup", {"source_id": "p1", "title": "Paper A"}),
        ]
    )
    aug = ProfileAugmenter(FakeEmbedder(), store)
    prompt = aug.build_prompt({"indigenous_status": "Métis"})
    assert store.calls == [("profiles", 3)]
    assert "[From: Paper A]\nGuidance A" in prompt and "Dup" not in prompt
    assert aug.last_source_titles == ["Paper A"]


def test_augmenter_survives_a_failing_store():
    class Broken:
        def search(self, *a, **k):
            raise RuntimeError("down")

    prompt = ProfileAugmenter(FakeEmbedder(), Broken()).build_prompt({"gender": "Non-binary"})
    assert "Non-binary" in prompt and "Research-backed" not in prompt
