"""
config.py — Application configuration
========================================
All runtime parameters are read from environment variables (or a .env file).
APP_ENV=local|aws selects the default profile for every adapter group;
individual values are overridden per-environment via env (GROUP__FIELD).

Usage
-----
    from responsible_rag.config import get_settings

    cfg = get_settings()          # cached singleton
    print(cfg.llm.answer_model)
"""

from functools import lru_cache
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# ── Adapter settings groups ──────────────────────────────────────────────────
# Field defaults describe the LOCAL deploy. `_AWS_PROFILE` overrides them when
# APP_ENV=aws. Any value can still be set by env var: GROUP__FIELD, e.g.
# LLM__ANSWER_MODEL=... or RERANK__REGION=eu-central-1.


class LLMSettings(BaseModel):
    base_url: str = "http://host.docker.internal:11434/v1"   # Ollama
    api_key: str = "ollama"                                  # ignored by Ollama
    answer_model: str = "qwen3:8b"
    router_model: str = "qwen3:8b"
    memory_model: str = "qwen3:8b"
    fallback_model: str = ""          # empty = no fallback
    temperature: float = 0.2
    router_timeout: float = 8.0       # seconds, per request
    answer_timeout: float = 30.0
    memory_timeout: float = 15.0
    router_max_tokens: int = 200
    answer_max_tokens: int = 1200
    memory_max_tokens: int = 400
    aws_region: str = "us-east-2"     # Bedrock auth (SigV4) when api_key is empty
    max_retries: int = Field(default=2, ge=0)    # on 429/5xx/transport errors, with jitter
    reasoning_effort: Literal["low", "medium", "high"] = "low"   # gpt-oss only
    max_output_chars: int = 8000      # guardrail cap on a reply


class EmbeddingSettings(BaseModel):
    provider: Literal["ollama", "bedrock"] = "ollama"
    model: str = "bge-large"
    dimension: int = 1024
    base_url: str = "http://host.docker.internal:11434"
    aws_region: str = "us-east-2"


class VectorSettings(BaseModel):
    provider: Literal["qdrant", "s3vectors"] = "qdrant"
    qdrant_host: str = "127.0.0.1"    # not "localhost": avoids IPv6 issues on Windows
    qdrant_port: int = 6333
    kb_collection: str = "rag_kb_collection"
    profiles_collection: str = "rag_profiles_collection"
    s3vectors_bucket: str = ""
    s3vectors_kb_index: str = "kb-chunks"       # S3 Vectors names need >= 3 chars
    s3vectors_profiles_index: str = "profiles-chunks"
    aws_region: str = "us-east-2"


class RerankSettings(BaseModel):
    provider: Literal["llamacpp", "bedrock"] = "llamacpp"
    base_url: str = "http://host.docker.internal:8081"
    model: str = "bge-reranker-v2-m3"
    region: str = "us-west-2"         # Bedrock rerank is not offered in us-east-2
    top_n: int = Field(default=6, ge=1)
    candidates: int = Field(default=15, ge=1, le=15)   # first-stage hits sent to the reranker (max 15)
    min_score: float = Field(default=0.01, ge=0, le=1)


class BlobSettings(BaseModel):
    provider: Literal["local", "s3"] = "local"
    local_dir: str = "../storage/uploads"
    bucket: str = ""
    part_size: int = 10 * 1024 * 1024
    max_upload_bytes: int = 2 * 1024**3
    aws_region: str = "us-east-2"


class QueueSettings(BaseModel):
    provider: Literal["local", "sqs"] = "local"
    queue_url: str = ""
    aws_region: str = "us-east-2"


class TranscribeSettings(BaseModel):
    provider: Literal["whispercpp", "aws"] = "whispercpp"
    base_url: str = "http://host.docker.internal:8082"
    aws_region: str = "us-east-2"


class MailSettings(BaseModel):
    provider: Literal["smtp", "ses"] = "smtp"
    smtp_host: str = "mailpit"        # dev catcher; set a real relay for production SMTP
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    from_address: str = "no-reply@localhost"   # SMTP From and SES source
    aws_region: str = "us-east-2"


class DynamoSettings(BaseModel):
    endpoint_url: str = ""            # DynamoDB Local when set; empty = real AWS
    table_prefix: str = ""
    region: str = "us-east-2"


class ArchiveSettings(BaseModel):
    enabled: bool = False             # S3 conversation replica; the Archiver Lambda runs only on AWS


class AuthSettings(BaseModel):
    jwt_secret: str = "dev-secret-change-in-production-0123456789"
    jwt_algorithm: str = "HS256"
    token_expire_minutes: int = 1440
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"
    admin_email: str = "admin@example.com"   # seeded once as a role=admin user
    admin_password: str = ""


class RateLimitSettings(BaseModel):
    turns_per_hour: int = 30
    turns_per_day: int = 200
    max_question_chars: int = 4096


# AWS profile: overrides of the defaults above, deep-merged under explicit env.
_AWS_PROFILE: dict[str, dict[str, Any]] = {
    "llm": {
        "base_url": "https://bedrock-mantle.us-east-2.api.aws/v1",
        "api_key": "",                # empty: requests are SigV4-signed by the role
        "router_timeout": 5.0,        # 25 s turn budget (spec §8): router 5 s, answer 18 s
        "answer_timeout": 18.0,
        # Two memory calls run inside the request and are skipped on timeout, so they
        # add at most 6 s; with router 5 + answer 18 the all-slow worst case still
        # brushes API Gateway's 29 s cap, but typical Bedrock turns finish far below it.
        "memory_timeout": 3.0,
        "answer_model": "openai.gpt-oss-120b",
        "router_model": "openai.gpt-oss-20b",
        "memory_model": "openai.gpt-oss-20b",
        "fallback_model": "qwen.qwen3-235b-a22b-2507",
    },
    "embeddings": {"provider": "bedrock", "model": "amazon.titan-embed-text-v2:0"},
    "vectors": {"provider": "s3vectors"},
    "rerank": {"provider": "bedrock", "model": "amazon.rerank-v1:0"},
    "blob": {"provider": "s3"},
    "queue": {"provider": "sqs"},
    "transcribe": {"provider": "aws"},
    "mail": {"provider": "ses"},
}


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Settings(BaseSettings):
    """
    Application settings.

    Flat fields map 1-to-1 to an env var of the same name (case-insensitive);
    nested groups use ``GROUP__FIELD``. See local/.env.example.
    """

    app_env: Literal["local", "aws"] = "local"

    llm: LLMSettings = LLMSettings()
    embeddings: EmbeddingSettings = EmbeddingSettings()
    vectors: VectorSettings = VectorSettings()
    rerank: RerankSettings = RerankSettings()
    blob: BlobSettings = BlobSettings()
    queue: QueueSettings = QueueSettings()
    transcribe: TranscribeSettings = TranscribeSettings()
    mail: MailSettings = MailSettings()
    dynamodb: DynamoSettings = DynamoSettings()
    archive: ArchiveSettings = ArchiveSettings()
    auth: AuthSettings = AuthSettings()
    limits: RateLimitSettings = RateLimitSettings()

    @model_validator(mode="before")
    @classmethod
    def _apply_profile(cls, data: Any) -> Any:
        """Layer the AWS profile under whatever the environment set explicitly."""
        if isinstance(data, dict) and str(data.get("app_env", "local")).lower() == "aws":
            return _merge(_AWS_PROFILE, data)
        return data

    # ── LEGACY — removed by B3/L1 (storage paths, Caddy domain) ───────────────
    resources_dir: str = "../storage/resources"
    upload_dir: str = "../storage/uploads"
    domain: str = ""

    # ── Frontend URL (OAuth redirects & email verification links) ─────────────
    frontend_url: str = "http://localhost:5173"

    # ── Chunking ──────────────────────────────────────────────────────────────
    fallback_chunk_size: int = 1000
    chunk_overlap: int = 200

    # ── Retrieval ─────────────────────────────────────────────────────────────
    # Dense candidates below this cosine similarity are dropped before reranking.
    # Top-N / candidates / rerank floor live in `rerank.*`.
    retrieval_min_relevance: float = 0.40  # embedding-model dependent

    # ── Conversation memory ───────────────────────────────────────────────────
    memory_window_tokens: int = 2000       # roll the window past this budget
    memory_history_fetch_limit: int = 60   # messages read per turn
    # ── Chat history storage ──────────────────────────────────────────────
    # Users who decline history storage keep their conversation in the worker's
    # memory only, evicted after this idle TTL.
    chat_history_default_consent: bool = True
    ephemeral_history_ttl_seconds: int = 3600

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",          # Silently ignore unknown env vars
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached, application-wide Settings singleton."""
    return Settings()
