"""Embedder adapters (``ports.Embedder``) and vector sanity checks."""

import math


class EmbeddingValidationError(RuntimeError):
    """Raised when an embedding vector fails validation (corrupted)."""


def validate_embedding(embedding: list[float], label: str = "embedding") -> None:
    """Validate a single embedding vector for corruption."""
    if not embedding:
        raise EmbeddingValidationError(f"{label} is empty")
    if all(v == 0.0 for v in embedding):
        raise EmbeddingValidationError(f"{label} is all zeros — possible API failure")
    for i, v in enumerate(embedding):
        if math.isnan(v):
            raise EmbeddingValidationError(f"{label} contains NaN at index {i}")
        if math.isinf(v):
            raise EmbeddingValidationError(f"{label} contains infinity at index {i}")


def validate_embeddings(
    embeddings: list[list[float]],
    expected_dim: int | None = None,
) -> None:
    """Validate a batch of embedding vectors."""
    if not embeddings:
        raise EmbeddingValidationError("embedding batch is empty")
    for i, emb in enumerate(embeddings):
        validate_embedding(emb, label=f"embedding[{i}]")
    if expected_dim is not None:
        for i, emb in enumerate(embeddings):
            if len(emb) != expected_dim:
                raise EmbeddingValidationError(
                    f"embedding[{i}] has {len(emb)} dimensions, expected {expected_dim}"
                )


def clean_text(text: str) -> str:
    """Embedding services reject empty strings; use a placeholder instead."""
    return text if text and text.strip() else "."
