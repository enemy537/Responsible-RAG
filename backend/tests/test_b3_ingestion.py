"""B3: multipart uploads, job queue, transcribers, ingest worker, SQS Lambda."""

import hashlib
import json
from contextlib import contextmanager

import boto3
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from moto import mock_aws

from responsible_rag.adapters.blob import LocalBlobStore, S3BlobStore
from responsible_rag.adapters.ports import CompletedPart, TranscriptionError
from responsible_rag.adapters.queue import JobPending, LocalJobQueue, SqsJobQueue
from responsible_rag.adapters.transcribe import AwsTranscriber, WhisperCppTranscriber
from responsible_rag.api.routes.admin import uploads
from responsible_rag.api.security import require_admin
from responsible_rag.config import Settings, get_settings
from responsible_rag.ingest.catalog import InMemoryCatalog, get_catalog
from responsible_rag.ingest.worker import IngestWorker, blob_key

MB = 1024 * 1024


def settings(tmp_path, **blob) -> Settings:
    return Settings(blob={"local_dir": str(tmp_path / "blobs"), "bucket": "bkt", **blob})


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ── blob stores ──────────────────────────────────────────────────────────────


def test_local_blob_multipart_roundtrip(tmp_path):
    store = LocalBlobStore(settings(tmp_path))
    handle = store.create_upload("uploads/s1/a.txt", "text/plain", 6)
    e2 = store.put_part(handle.upload_id, 2, b"def")
    e1 = store.put_part(handle.upload_id, 1, b"abc")
    store.complete_upload("uploads/s1/a.txt", handle.upload_id, [CompletedPart(2, e2), CompletedPart(1, e1)])
    with store.open("uploads/s1/a.txt") as f:
        assert f.read() == b"abcdef"
    assert not (tmp_path / "blobs" / "tmp" / handle.upload_id).exists()
    store.delete("uploads/s1/a.txt")
    store.delete("uploads/s1/a.txt")  # idempotent
    assert not (tmp_path / "blobs" / "uploads" / "s1" / "a.txt").exists()


def test_local_blob_rejects_bad_etag_missing_part_and_traversal(tmp_path):
    store = LocalBlobStore(settings(tmp_path))
    h = store.create_upload("k/a", "x", 1)
    store.put_part(h.upload_id, 1, b"x")
    with pytest.raises(ValueError, match="ETag"):
        store.complete_upload("k/a", h.upload_id, [CompletedPart(1, '"bad"')])
    with pytest.raises(ValueError, match="not uploaded"):
        store.complete_upload("k/a", h.upload_id, [CompletedPart(2, "x")])
    with pytest.raises(ValueError):
        store.open("../../etc/passwd")
    store.abort_upload("k/a", h.upload_id)
    with pytest.raises(FileNotFoundError):
        store.put_part(h.upload_id, 1, b"x")


@mock_aws
def test_s3_blob_multipart_with_presigned_urls(tmp_path):
    boto3.client("s3", region_name="us-east-2").create_bucket(
        Bucket="bkt", CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
    )
    store = S3BlobStore(settings(tmp_path))
    h = store.create_upload("uploads/s1/a.bin", "application/octet-stream", 10)
    parts = store.presign_parts("uploads/s1/a.bin", h.upload_id, [1, 2])
    assert [p.number for p in parts] == [1, 2]
    assert "partNumber=2" in parts[1].url and "X-Amz-Expires=3600" in parts[1].url
    s3 = boto3.client("s3", region_name="us-east-2")
    done = []
    for n, body in ((1, b"a" * (5 * MB)), (2, b"tail")):
        etag = s3.upload_part(Bucket="bkt", Key="uploads/s1/a.bin", UploadId=h.upload_id, PartNumber=n, Body=body)["ETag"]
        done.append(CompletedPart(n, etag))
    store.complete_upload("uploads/s1/a.bin", h.upload_id, done)
    with store.open("uploads/s1/a.bin") as f:
        assert len(f.read()) == 5 * MB + 4
    store.delete("uploads/s1/a.bin")
    assert "Contents" not in s3.list_objects_v2(Bucket="bkt")


@mock_aws
def test_s3_abort_upload(tmp_path):
    boto3.client("s3", region_name="us-east-2").create_bucket(
        Bucket="bkt", CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
    )
    store = S3BlobStore(settings(tmp_path))
    h = store.create_upload("k", "x", 1)
    store.abort_upload("k", h.upload_id)
    assert not boto3.client("s3", region_name="us-east-2").list_multipart_uploads(Bucket="bkt").get("Uploads")


# ── queues ───────────────────────────────────────────────────────────────────


@mock_aws
def test_sqs_queue_enqueue(tmp_path):
    sqs = boto3.client("sqs", region_name="us-east-2")
    url = sqs.create_queue(QueueName="ingest")["QueueUrl"]
    SqsJobQueue(Settings(queue={"queue_url": url})).enqueue({"source_id": "s1", "stage": "start"})
    body = sqs.receive_message(QueueUrl=url)["Messages"][0]["Body"]
    assert json.loads(body) == {"source_id": "s1", "stage": "start"}


def test_local_queue_runs_retries_and_polls():
    calls: list[tuple[str, bool]] = []
    state = {"n": 0}

    def handler(job, *, final_attempt):
        calls.append((job["id"], final_attempt))
        if job["id"] == "flaky" and state["n"] < 2:
            state["n"] += 1
            raise RuntimeError("boom")
        if job["id"] == "wait" and state["n"] < 3:
            state["n"] += 1
            raise JobPending("x")

    q = LocalJobQueue(handler=handler, poll_seconds=0.01)
    q.enqueue({"id": "flaky"})
    q.join()
    assert calls == [("flaky", False), ("flaky", False), ("flaky", True)]
    calls.clear()
    state["n"] = 1
    q.enqueue({"id": "wait"})
    q.join()
    assert len(calls) == 3  # pending twice, then done; pending does not count as a failed attempt


# ── transcribers ─────────────────────────────────────────────────────────────


class FakeBlob:
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def open(self, key):
        import io

        if key not in self.files:
            raise FileNotFoundError(key)
        return io.BytesIO(self.files[key])

    def delete(self, key):
        self.deleted.append(key)
        self.files.pop(key, None)


def test_whisper_cpp_transcriber(monkeypatch, tmp_path):
    blob = FakeBlob()
    blob.files["uploads/s1/talk.mp4"] = b"video"
    monkeypatch.setattr("responsible_rag.adapters.factory.get_blob_store", lambda: blob)
    seen = {}

    def respond(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["has_file"] = b"video" in request.content
        return httpx.Response(200, json={"text": " hello world "})

    t = WhisperCppTranscriber(settings(tmp_path), client=httpx.Client(transport=httpx.MockTransport(respond)))
    handle = t.start("uploads/s1/talk.mp4")
    assert t.result(handle) == "hello world"
    assert seen["url"].endswith("/inference") and seen["has_file"]
    t.delete(handle)
    with pytest.raises(TranscriptionError):
        t.result(handle)


def test_whisper_cpp_failure_surfaces_on_result(monkeypatch, tmp_path):
    blob = FakeBlob()
    blob.files["uploads/s1/a.mp3"] = b"x"
    monkeypatch.setattr("responsible_rag.adapters.factory.get_blob_store", lambda: blob)
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    t = WhisperCppTranscriber(settings(tmp_path), client=client)
    with pytest.raises(TranscriptionError):
        t.result(t.start("uploads/s1/a.mp3"))


@mock_aws
def test_aws_transcriber_start_poll_result_delete(tmp_path):
    s3 = boto3.client("s3", region_name="us-east-2")
    s3.create_bucket(Bucket="bkt", CreateBucketConfiguration={"LocationConstraint": "us-east-2"})
    s3.put_object(Bucket="bkt", Key="uploads/s1/a.mp3", Body=b"x")
    t = AwsTranscriber(settings(tmp_path))
    handle = t.start("uploads/s1/a.mp3")
    assert handle == "rrag-s1"
    assert t.start("uploads/s1/a.mp3") == handle  # redelivery does not raise
    transcript = {"results": {"transcripts": [{"transcript": "spoken words"}]}}
    s3.put_object(Bucket="bkt", Key="transcripts/rrag-s1.json", Body=json.dumps(transcript))
    result, polls = None, 0
    while result is None and polls < 10:  # moto advances the job state on each poll
        result, polls = t.result(handle), polls + 1
    assert result == "spoken words"
    t.delete(handle)
    assert "Contents" not in s3.list_objects_v2(Bucket="bkt", Prefix="transcripts/")


# ── worker ───────────────────────────────────────────────────────────────────


class FakeEmbedder:
    dimension = 3

    def embed_documents(self, texts):
        return [[1.0, 0.0, 0.0] for _ in texts]

    def embed_query(self, text):
        return [1.0, 0.0, 0.0]


class FakeVectors:
    def __init__(self):
        self.records: dict[str, list] = {}

    def upsert(self, index, records):
        self.records.setdefault(index, []).extend(records)

    def delete_by_source(self, index, source_id):
        self.records[index] = [r for r in self.records.get(index, []) if r.metadata["source_id"] != source_id]


class FakeChunker:
    def chunk(self, docs):
        return docs


class FakeTranscriber:
    def __init__(self, outcomes):
        self.outcomes, self.started, self.deleted = list(outcomes), [], []

    def start(self, key):
        self.started.append(key)
        return "rrag-" + key.split("/")[1]

    def result(self, handle):
        out = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(out, Exception):
            raise out
        return out

    def delete(self, handle):
        self.deleted.append(handle)


class FakeQueue:
    def __init__(self):
        self.jobs = []

    def enqueue(self, job):
        self.jobs.append(job)


def make_row(source_id="s1", filename="a.txt", data=b"Hello ingestion world.", **extra):
    return {
        "source_id": source_id, "kb": "kb", "status": "processing", "title": "T", "authors": ["A"],
        "source_type": "text", "original_filename": filename, "sha256": sha(data), "size_bytes": len(data),
        "url": "https://ref", **extra,
    }


@pytest.fixture
def env():
    catalog, blob, vectors = InMemoryCatalog(), FakeBlob(), FakeVectors()
    queue = FakeQueue()

    def build(transcriber=None, poll=False):
        return IngestWorker(
            catalog, blob, transcriber or FakeTranscriber(["unused"]), FakeEmbedder(), vectors,
            chunker=FakeChunker(), queue=queue, poll_transcripts=poll,
        )

    return catalog, blob, vectors, queue, build


def put_file(env, row, data):
    catalog, blob, *_ = env
    catalog.create(row)
    blob.files[blob_key(row["source_id"], row["original_filename"])] = data


def test_worker_indexes_text_and_deletes_raw_file(env):
    catalog, blob, vectors, _, build = env
    put_file(env, make_row(), b"Hello ingestion world.")
    build().process({"source_id": "s1", "stage": "start"})
    row = catalog.get("s1")
    assert row["status"] == "indexed" and row["chunk_count"] == 1 and row["ingested_at"]
    rec = vectors.records["kb"][0]
    assert rec.metadata["source_id"] == "s1" and rec.metadata["title"] == "T" and "Hello" in rec.text
    assert blob.files == {} and blob.deleted == ["uploads/s1/a.txt"]
    assert row["sha256"] and row["original_filename"] == "a.txt"  # reference kept


def test_worker_is_idempotent(env):
    catalog, _, vectors, _, build = env
    put_file(env, make_row(), b"Hello ingestion world.")
    w = build()
    w.process({"source_id": "s1", "stage": "start"})
    w.process({"source_id": "s1", "stage": "start"})  # redelivery after completion
    assert len(vectors.records["kb"]) == 1
    w.process({"source_id": "missing", "stage": "start"})  # unknown source dropped silently


def test_worker_reindex_replaces_instead_of_duplicating(env):
    catalog, _, vectors, _, build = env
    put_file(env, make_row(), b"Hello ingestion world.")
    w = build()
    w.process({"source_id": "s1", "stage": "start"})
    catalog.set_status("s1", "processing")
    env[1].files["uploads/s1/a.txt"] = b"Hello ingestion world."
    w.process({"source_id": "s1", "stage": "start"})
    assert len(vectors.records["kb"]) == 1


def test_worker_rejects_sha_mismatch_and_cleans_up(env):
    catalog, blob, vectors, _, build = env
    put_file(env, make_row(), b"Hello ingestion world.")
    blob.files["uploads/s1/a.txt"] = b"tampered"
    build().process({"source_id": "s1", "stage": "start"})
    assert catalog.get("s1")["status"] == "error"
    assert "SHA-256" in catalog.get("s1")["error_message"]
    assert blob.files == {} and not vectors.records


def test_worker_rejects_duplicate_hash(env):
    catalog, blob, _, _, build = env
    data = b"Hello ingestion world."
    catalog.create(make_row("orig", data=data, status="indexed"))
    put_file(env, make_row("dup", data=data), data)
    build().process({"source_id": "dup", "stage": "start"})
    row = catalog.get("dup")
    assert row["status"] == "error" and "Duplicate" in row["error_message"] and "orig" in row["error_message"]
    assert blob.files == {}


def test_worker_missing_file_is_permanent_error(env):
    catalog, _, _, _, build = env
    catalog.create(make_row())
    build().process({"source_id": "s1", "stage": "start"})
    assert "missing" in catalog.get("s1")["error_message"]


def test_worker_transient_error_retries_then_fails_on_final_attempt(env):
    catalog, blob, _, _, build = env
    put_file(env, make_row(), b"Hello ingestion world.")

    class Boom(FakeEmbedder):
        def embed_documents(self, texts):
            raise ConnectionError("embedder down")

    w = build()
    w.embedder = Boom()
    with pytest.raises(ConnectionError):
        w.process({"source_id": "s1", "stage": "start"}, final_attempt=False)
    assert catalog.get("s1")["status"] == "processing" and blob.files  # kept for the retry
    w.process({"source_id": "s1", "stage": "start"}, final_attempt=True)
    assert catalog.get("s1")["status"] == "error" and blob.files == {}


def test_worker_media_transcript_event_flow_aws(env):
    catalog, blob, vectors, queue, build = env
    row = make_row(filename="talk.mp4", source_type="video", data=b"video")
    put_file(env, row, b"video")
    tr = FakeTranscriber([None, "spoken words here"])
    w = build(tr, poll=False)
    w.process({"source_id": "s1", "stage": "start"})
    assert catalog.get("s1")["status"] == "transcribing" and not queue.jobs  # S3 event drives stage 2
    assert tr.started == ["uploads/s1/talk.mp4"]
    w.process({"source_id": "s1", "stage": "transcript", "handle": "rrag-s1"})
    assert catalog.get("s1")["status"] == "indexed"
    assert vectors.records["kb"][0].text == "spoken words here"
    assert blob.files == {} and tr.deleted == ["rrag-s1"]


def test_worker_media_local_polls_through_queue(env):
    catalog, _, _, queue, build = env
    put_file(env, make_row(filename="a.mp3", source_type="audio", data=b"snd"), b"snd")
    build(FakeTranscriber([None, "words"]), poll=True).process({"source_id": "s1", "stage": "start"})
    assert queue.jobs == [{"source_id": "s1", "stage": "transcript", "handle": "rrag-s1"}]


def test_worker_pending_transcript_raises_job_pending(env):
    put_file(env, make_row(filename="a.mp3", source_type="audio", data=b"snd"), b"snd")
    env[0].set_status("s1", "transcribing")
    with pytest.raises(JobPending):
        env[4](FakeTranscriber([None])).process({"source_id": "s1", "stage": "transcript", "handle": "rrag-s1"})


def test_worker_failed_transcription_is_permanent_and_cleans_up(env):
    catalog, blob, _, _, build = env
    put_file(env, make_row(filename="a.mp3", source_type="audio", data=b"snd"), b"snd")
    tr = FakeTranscriber([TranscriptionError("bad codec")])
    build(tr).process({"source_id": "s1", "stage": "start"})
    assert "bad codec" in catalog.get("s1")["error_message"]
    assert blob.files == {} and tr.deleted == ["rrag-s1"]


def test_worker_empty_transcript_fails(env):
    catalog, *_, build = env
    put_file(env, make_row(filename="a.mp3", source_type="audio", data=b"snd"), b"snd")
    build(FakeTranscriber(["  "])).process({"source_id": "s1", "stage": "start"})
    assert catalog.get("s1")["status"] == "error"


def test_worker_webpage(env, monkeypatch):
    from langchain_core.documents import Document

    catalog, _, vectors, _, build = env
    catalog.create({"source_id": "w1", "kb": "profiles", "status": "processing", "source_type": "webpage",
                    "url": "https://example.org", "title": "W"})

    class FakeLoader:
        async def load(self, target):
            return [Document(page_content="page text", metadata={})]

    class FakeLoaders:
        def for_source_type(self, t):
            return FakeLoader()

    w = build()
    w._loaders = FakeLoaders()
    w.process({"source_id": "w1", "stage": "start"})
    assert catalog.get("w1")["status"] == "indexed" and vectors.records["profiles"][0].text == "page text"


# ── routes ───────────────────────────────────────────────────────────────────


@pytest.fixture
def client(tmp_path):
    cfg = settings(tmp_path, max_upload_bytes=100)
    catalog, queue = InMemoryCatalog(), FakeQueue()
    blob = LocalBlobStore(cfg)
    app = FastAPI()
    app.include_router(uploads.router, prefix="/api/v1/admin/sources")
    app.dependency_overrides.update({
        require_admin: lambda: {"role": "admin"}, get_catalog: lambda: catalog, get_settings: lambda: cfg,
        uploads.get_blob: lambda: blob, uploads.get_queue: lambda: queue,
    })
    c = TestClient(app)
    c.catalog, c.queue, c.blob = catalog, queue, blob
    return c


BASE = "/api/v1/admin/sources"


def start(client, data=b"hello world", name="a.txt", **meta):
    return client.post(f"{BASE}/uploads", json={
        "filename": name, "size": len(data), "content_type": "text/plain", "sha256": sha(data),
        "metadata": {"title": "Doc", **meta},
    })


def test_upload_flow_end_to_end(client):
    data = b"hello world"
    r = start(client, data, kb="profiles")
    assert r.status_code == 201
    body = r.json()
    assert len(body["parts"]) == 1 and body["parts"][0]["n"] == 1
    assert client.catalog.get(body["source_id"])["status"] == "uploading"
    put = client.put(body["parts"][0]["url"], content=data)
    etag = put.headers["etag"]
    done = client.post(f"{BASE}/uploads/{body['source_id']}/complete", json={"parts": [{"n": 1, "etag": etag}]})
    assert done.status_code == 202 and done.json()["status"] == "processing"
    assert client.queue.jobs == [{"source_id": body["source_id"], "stage": "start"}]
    row = client.catalog.get(body["source_id"])
    assert row["status"] == "processing" and row["kb"] == "profiles" and row["source_type"] == "text"
    with client.blob.open(blob_key(body["source_id"], "a.txt")) as f:
        assert f.read() == data


def test_upload_part_count_follows_part_size(tmp_path):
    cfg = settings(tmp_path, max_upload_bytes=100 * MB)
    app = FastAPI()
    app.include_router(uploads.router, prefix=BASE)
    cat = InMemoryCatalog()
    app.dependency_overrides.update({
        require_admin: lambda: {}, get_catalog: lambda: cat, get_settings: lambda: cfg,
        uploads.get_blob: lambda: LocalBlobStore(cfg),
    })
    c = TestClient(app)

    def parts_for(size):
        return len(c.post(f"{BASE}/uploads", json={
            "filename": "a.pdf", "size": size, "sha256": sha(str(size).encode()), "content_type": "application/pdf",
        }).json()["parts"])

    assert parts_for(10 * MB) == 1  # <= 10 MB is a single part
    assert parts_for(10 * MB + 1) == 2
    assert parts_for(35 * MB) == 4


def test_upload_validation(client):
    assert start(client, name="a.exe").status_code == 400
    assert start(client, b"x" * 101).status_code == 413
    assert client.post(f"{BASE}/uploads", json={"filename": "a.txt", "size": 1, "sha256": "zz"}).status_code == 422
    first = start(client)
    assert first.status_code == 201
    dup = start(client)
    assert dup.status_code == 409 and first.json()["source_id"] in dup.json()["detail"]


def test_complete_errors_and_abort(client):
    assert client.post(f"{BASE}/uploads/nope/complete", json={"parts": [{"n": 1, "etag": "x"}]}).status_code == 404
    body = start(client).json()
    sid = body["source_id"]
    bad = client.post(f"{BASE}/uploads/{sid}/complete", json={"parts": [{"n": 1, "etag": "x"}]})
    assert bad.status_code == 400 and not client.queue.jobs
    assert client.delete(f"{BASE}/uploads/{sid}").json()["status"] == "aborted"
    assert client.catalog.get(sid) is None
    assert client.delete(f"{BASE}/uploads/{sid}").status_code == 404


def test_complete_twice_conflicts(client):
    data = b"hello world"
    body = start(client, data).json()
    etag = client.put(body["parts"][0]["url"], content=data).headers["etag"]
    payload = {"parts": [{"n": 1, "etag": etag}]}
    assert client.post(f"{BASE}/uploads/{body['source_id']}/complete", json=payload).status_code == 202
    assert client.post(f"{BASE}/uploads/{body['source_id']}/complete", json=payload).status_code == 409
    assert client.delete(f"{BASE}/uploads/{body['source_id']}").status_code == 409


def test_local_part_endpoint_unknown_upload(client):
    assert client.put(f"{BASE}/uploads/parts/deadbeef/1", content=b"x").status_code == 404


def test_url_source(client):
    r = client.post(f"{BASE}/url", json={"url": "https://example.org/p", "metadata": {"title": "P"}})
    assert r.status_code == 202
    sid = r.json()["source_id"]
    row = client.catalog.get(sid)
    assert row["source_type"] == "webpage" and row["url"] == "https://example.org/p" and row["title"] == "P"
    assert client.queue.jobs == [{"source_id": sid, "stage": "start"}]
    assert client.post(f"{BASE}/url", json={"url": "ftp://x"}).status_code == 422


def test_admin_required():
    app = FastAPI()
    app.include_router(uploads.router, prefix=BASE)
    app.dependency_overrides[get_catalog] = InMemoryCatalog  # the real require_admin needs a bearer token
    assert TestClient(app).post(f"{BASE}/uploads", json={}).status_code in (401, 403)


# ── Lambda ───────────────────────────────────────────────────────────────────


@contextmanager
def lambda_env(monkeypatch, fail_ids=()):
    seen = []

    def fake_process(job, *, final_attempt):
        seen.append((job, final_attempt))
        if job["source_id"] in fail_ids:
            raise RuntimeError("boom")

    monkeypatch.setattr("responsible_rag.ingest.worker.process_job", fake_process)
    yield seen


def load_handler():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "ingest_handler", Path(__file__).parents[1] / "lambdas" / "ingest_handler.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_lambda_partial_batch_failures_and_s3_events(monkeypatch):
    handler = load_handler().handler
    s3_body = {"Records": [{"s3": {"object": {"key": "transcripts/rrag-s2.json"}}},
                           {"s3": {"object": {"key": "uploads/s9/x.mp3"}}}]}
    event = {"Records": [
        {"messageId": "m1", "body": json.dumps({"source_id": "s1", "stage": "start"}),
         "attributes": {"ApproximateReceiveCount": "1"}},
        {"messageId": "m2", "body": json.dumps({"source_id": "bad", "stage": "start"}),
         "attributes": {"ApproximateReceiveCount": "3"}},
        {"messageId": "m3", "body": json.dumps(s3_body), "attributes": {"ApproximateReceiveCount": "1"}},
    ]}
    with lambda_env(monkeypatch, fail_ids={"bad"}) as seen:
        result = handler(event, None)
    assert result == {"batchItemFailures": [{"itemIdentifier": "m2"}]}
    assert ({"source_id": "s1", "stage": "start"}, False) in seen
    assert ({"source_id": "bad", "stage": "start"}, True) in seen  # third delivery is the final attempt
    assert ({"source_id": "s2", "stage": "transcript", "handle": "rrag-s2"}, False) in seen
    assert len(seen) == 3  # the non-transcript S3 record is ignored


def test_no_youtube_or_cloudflare_left():
    from pathlib import Path

    root = Path(__file__).parents[1] / "src" / "responsible_rag"
    assert not (root / "ingest" / "youtube.py").exists()
    assert not (root / "ingest" / "cloudflare.py").exists()
    assert not (root / "api" / "routes" / "metadata.py").exists()
    assert not any("youtube" in r.path for r in uploads.router.routes)
