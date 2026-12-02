"""
config.py — Application configuration
========================================
All runtime parameters are read from environment variables (or a .env file).
Change defaults here **or** override them per-environment via .env / Docker
environment injection — no code changes required.

Usage
-----
    from src.core.config import get_settings

    cfg = get_settings()          # cached singleton
    print(cfg.llm_model)
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings.

    All fields map 1-to-1 to an environment variable of the same name
    (case-insensitive).  See example.env for a fully annotated reference.
    """

    # ── LLM ───────────────────────────────────────────────────────────────────
    llm_model: str = "deepseek-chat"
    llm_profile: str = "deepseek-v4-flash"
    llm_temperature: float = 0.5
    deepseek_api_key: str = ""

    # ── Embeddings (Hugging Face Inference API) ───────────────────────────────
    embedding_model: str = "BAAI/bge-large-en-v1.5"
    huggingfacehub_api_token: str = ""     # hf_… token with inference permission

    # ── Embedding provider ────────────────────────────────────────────────────
    # "tei" → uses Hugging Face Text Embeddings Inference server (default)
    # "cloudflare" → uses Cloudflare Workers AI (requires account id + token)
    # "huggingface" → uses Hugging Face Inference API (requires token)
    embedding_provider: str = "tei"
    local_embedding_url: str = ""   # MUST be set in .env when using tei

    # ── Cloudflare Workers AI (embeddings + transcription) ─────────────────
    cloudflare_api_token: str = ""
    cloudflare_account_id: str = ""
    # Must produce the same vectors as the existing index (bge-large + CLS
    # pooling matches TEI's BAAI/bge-large-en-v1.5); changing it means re-indexing.
    cloudflare_embedding_model: str = "@cf/baai/bge-large-en-v1.5"

    # ── Auth ───────────────────────────────────────────────────────────────
    auth_secret_key: str = "dev-secret-change-in-production-0123456789"
    auth_algorithm: str = "HS256"
    auth_token_expire_minutes: int = 1440        # 24 hours

    # ── Admin credentials (login via .env, not in DB) ──────────────────────
    # Reads from DUMMY_ADMIN_EMAIL / DUMMY_ADMIN_PASSWORD in .env
    admin_email: str = "admin@domain.com"
    admin_password: str = "admin123"

    # ── Domain (used by Caddy in prod profile) ─────────────────────────────
    domain: str = ""

    # ── Frontend URL (OAuth redirects & email verification links) ─────────
    # Dev:     http://localhost:5173 (Vite) or http://localhost:3000 (Docker)
    # Prod:    https://YOUR_DOMAIN
    frontend_url: str = "http://localhost:5173"

    # ── Google OAuth ──────────────────────────────────────────────────────
    google_client_id: str = ""
    google_client_secret: str = ""
    # Must match "Authorized redirect URIs" in Google Cloud Console
    # Dev:  http://localhost:8000/api/v1/auth/google/callback
    # Prod: https://YOUR_DOMAIN/api/v1/auth/google/callback
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"

    # ── SMTP (email verification & password reset) ─────────────────────────
    # Real SMTP is used when smtp_user + smtp_password are set. Otherwise mail
    # goes to the dev catcher (smtp_dev_host, e.g. Mailpit) if configured, and
    # if neither is set, links are only logged (and returned as dev_*_url).
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True             # upgrade the real SMTP connection
    smtp_dev_host: str = ""                # unauthenticated, plaintext catcher
    smtp_dev_port: int = 1025

    # ── Chunking ──────────────────────────────────────────────────────────────
    use_semantic_chunking: bool = True
    fallback_chunk_size: int = 1000
    chunk_overlap: int = 200
    max_chunk_size: int = 2000             # Semantic chunks larger than this
                                           # trigger recursive fallback

    # ── Retrieval ─────────────────────────────────────────────────────────────
    # Every chunk whose fused relevance clears the floor is returned: no cap.
    retrieval_min_relevance: float = 0.40  # floor on fused relevance in [0,1]; embedding-model dependent
    # Relative weights, normalised by their sum. The dense weight must be
    # positive: the cosine cutoff pushed into Qdrant is derived from it.
    vec_weight: float = Field(default=0.7, gt=0)
    bm25_weight: float = Field(default=0.3, ge=0)

    # ── Re-ranking (second stage, cross-encoder) ──────────────────────────────
    # BAAI/bge-reranker-v2-m3-int8, run locally (see src/core/reranker.py).
    reranker_enabled: bool = True
    # Where the model files live. The Docker image sets it to the copy baked
    # in at build time; empty → fastembed's temp cache (downloads ~0.6 GB once).
    reranker_cache_dir: str = ""
    # Cross-encoder probability in [0,1] a chunk needs to be kept. On probe
    # questions, relevant chunks scored 0.011-0.998, related-but-not-answering
    # ones 0.002-0.009 and off-topic ones ~0: the bands nearly touch, so this
    # favours recall. Calibrate on real questions.
    reranker_min_score: float = Field(default=0.01, ge=0, le=1)

    # ── Conversation memory ───────────────────────────────────────────────────
    memory_window_tokens: int = 2000       # roll the window past this budget
    memory_history_fetch_limit: int = 60   # messages read per turn
    # ── Chat history storage ──────────────────────────────────────────────
    # Users who decline history storage keep their conversation in the worker's
    # memory only, evicted after this idle TTL.
    chat_history_default_consent: bool = True
    ephemeral_history_ttl_seconds: int = 3600
    ephemeral_history_max_conversations: int = 200
    # ── MongoDB ───────────────────────────────────────────────────────────────
    mongo_uri: str = ""
    mongo_db: str = "responsible_rag"

    # ── Vector store (Qdrant) ──────────────────────────────────────────────
    # Qdrant is a separate service — the backend connects via HTTP.
    # Use 127.0.0.1 instead of localhost to avoid IPv6 resolution issues on Windows.
    qdrant_host: str = "127.0.0.1"
    qdrant_port: int = 6333
    qdrant_collection_name: str = "rag_kb_collection"
    qdrant_profiles_collection_name: str = "rag_profiles_collection"

    # ── Storage paths ─────────────────────────────────────────────────────────
    resources_dir: str = "../storage/resources"
    upload_dir: str = "../storage/uploads"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",          # Silently ignore unknown env vars
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached, application-wide Settings singleton."""
    return Settings()
