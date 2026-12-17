"""Adapter factory: builds the configured adapter for each port, once per process.

Adapters are registered by import path and resolved lazily, so a Lambda only
imports the adapters it uses. Every adapter class takes the full ``Settings``.
"""

from __future__ import annotations

from functools import cache
from importlib import import_module
from typing import Any

from responsible_rag.adapters import ports
from responsible_rag.config import Settings, get_settings

_A = "responsible_rag.adapters"

# port -> provider -> "module:Class"
REGISTRY: dict[str, dict[str, str]] = {
    "llm": {"openai": f"{_A}.llm:OpenAICompatibleLLM"},
    "embeddings": {
        "ollama": f"{_A}.embeddings.ollama:OllamaEmbedder",
        "bedrock": f"{_A}.embeddings.bedrock:TitanEmbedder",
    },
    "vectors": {
        "qdrant": f"{_A}.vectors.qdrant:QdrantVectorStore",
        "s3vectors": f"{_A}.vectors.s3vectors:S3VectorStore",
    },
    "rerank": {
        "llamacpp": f"{_A}.rerank.llamacpp:LlamaCppReranker",
        "bedrock": f"{_A}.rerank.bedrock:BedrockReranker",
    },
    "blob": {
        "local": f"{_A}.blob:LocalBlobStore",
        "s3": f"{_A}.blob:S3BlobStore",
    },
    "queue": {
        "local": f"{_A}.queue:LocalJobQueue",
        "sqs": f"{_A}.queue:SqsJobQueue",
    },
    "transcribe": {
        "whispercpp": f"{_A}.transcribe:WhisperCppTranscriber",
        "aws": f"{_A}.transcribe:AwsTranscriber",
    },
    "mail": {
        "smtp": f"{_A}.mail:SmtpMailer",
        "ses": f"{_A}.mail:SesMailer",
    },
}


def _provider(cfg: Settings, port: str) -> str:
    # The LLM has a single OpenAI-compatible implementation; no provider switch.
    return "openai" if port == "llm" else getattr(cfg, port).provider


def validate(cfg: Settings | None = None) -> None:
    """Fail fast at startup on a provider with no registered adapter."""
    cfg = cfg or get_settings()
    for port, providers in REGISTRY.items():
        provider = _provider(cfg, port)
        if provider not in providers:
            raise ValueError(
                f"Unknown {port} provider {provider!r}; expected one of {sorted(providers)}"
            )


def _resolve(port: str, cfg: Settings) -> type:
    module, _, name = REGISTRY[port][_provider(cfg, port)].partition(":")
    try:
        return getattr(import_module(module), name)
    except (ImportError, AttributeError) as exc:
        raise RuntimeError(
            f"Adapter {module}:{name} for {port}={_provider(cfg, port)!r} is not available"
        ) from exc


def _build(port: str) -> Any:
    cfg = get_settings()
    validate(cfg)
    return _resolve(port, cfg)(cfg)


@cache
def get_llm() -> ports.LLM:
    return _build("llm")


@cache
def get_embedder() -> ports.Embedder:
    return _build("embeddings")


@cache
def get_vector_store() -> ports.VectorStore:
    return _build("vectors")


@cache
def get_reranker() -> ports.Reranker:
    return _build("rerank")


@cache
def get_blob_store() -> ports.BlobStore:
    return _build("blob")


@cache
def get_job_queue() -> ports.JobQueue:
    return _build("queue")


@cache
def get_transcriber() -> ports.Transcriber:
    return _build("transcribe")


@cache
def get_mailer() -> ports.Mailer:
    return _build("mail")


def reset_cache() -> None:
    """Drop cached adapters (tests, or after changing settings)."""
    for fn in (get_llm, get_embedder, get_vector_store, get_reranker, get_blob_store,
               get_job_queue, get_transcriber, get_mailer):
        fn.cache_clear()
