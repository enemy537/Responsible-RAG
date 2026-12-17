"""Adapter selection and settings profiles. No network, no real adapters."""

import sys
import types

import pytest

from responsible_rag.adapters import factory
from responsible_rag.config import Settings


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for key in ("APP_ENV", "LLM__ANSWER_MODEL", "RERANK__REGION", "VECTORS__PROVIDER"):
        monkeypatch.delenv(key, raising=False)
    factory.reset_cache()
    yield
    factory.reset_cache()


def settings(**env) -> Settings:
    return Settings(_env_file=None, **env)


def test_local_is_the_default_profile():
    cfg = settings()
    assert cfg.app_env == "local"
    assert cfg.llm.answer_model == "qwen3:8b"
    assert cfg.embeddings.provider == "ollama"
    assert cfg.vectors.provider == "qdrant"
    assert cfg.rerank.provider == "llamacpp"
    assert (cfg.blob.provider, cfg.queue.provider) == ("local", "local")
    assert (cfg.transcribe.provider, cfg.mail.provider) == ("whispercpp", "smtp")
    assert cfg.embeddings.dimension == 1024
    assert (cfg.rerank.top_n, cfg.rerank.candidates) == (6, 15)


def test_aws_profile_switches_every_adapter():
    cfg = settings(app_env="aws")
    assert cfg.llm.answer_model == "openai.gpt-oss-120b"
    assert cfg.llm.router_model == cfg.llm.memory_model == "openai.gpt-oss-20b"
    assert cfg.llm.fallback_model
    assert cfg.embeddings.provider == "bedrock"
    assert cfg.vectors.provider == "s3vectors"
    assert (cfg.rerank.provider, cfg.rerank.region) == ("bedrock", "us-west-2")
    assert (cfg.blob.provider, cfg.queue.provider) == ("s3", "sqs")
    assert (cfg.transcribe.provider, cfg.mail.provider) == ("aws", "ses")
    assert cfg.blob.part_size == 10 * 1024 * 1024


def test_env_loads_nested_and_overrides_profile(monkeypatch):
    monkeypatch.setenv("APP_ENV", "aws")
    monkeypatch.setenv("LLM__ANSWER_MODEL", "custom-model")
    monkeypatch.setenv("RERANK__REGION", "ca-central-1")
    cfg = settings()
    assert cfg.llm.answer_model == "custom-model"
    assert cfg.llm.router_model == "openai.gpt-oss-20b"  # profile still applies
    assert cfg.rerank.region == "ca-central-1"


def test_invalid_app_env_rejected():
    with pytest.raises(ValueError):
        settings(app_env="staging")


def test_invalid_provider_rejected_by_settings(monkeypatch):
    monkeypatch.setenv("VECTORS__PROVIDER", "pinecone")
    with pytest.raises(ValueError):
        settings()


def test_validate_fails_fast_on_unregistered_provider(monkeypatch):
    monkeypatch.setitem(factory.REGISTRY, "vectors", {"qdrant": "x:Y"})
    with pytest.raises(ValueError, match="Unknown vectors provider 's3vectors'"):
        factory.validate(settings(app_env="aws"))


def test_validate_passes_for_both_profiles():
    factory.validate(settings())
    factory.validate(settings(app_env="aws"))


def test_factory_builds_selected_adapter_once(monkeypatch):
    module = types.ModuleType("fake_vectors")

    class FakeStore:
        def __init__(self, cfg):
            self.cfg = cfg

    module.FakeStore = FakeStore
    monkeypatch.setitem(sys.modules, "fake_vectors", module)
    monkeypatch.setitem(factory.REGISTRY["vectors"], "qdrant", "fake_vectors:FakeStore")
    monkeypatch.setattr(factory, "get_settings", lambda: settings())

    store = factory.get_vector_store()
    assert isinstance(store, FakeStore)
    assert factory.get_vector_store() is store


def test_missing_adapter_gives_clear_error(monkeypatch):
    monkeypatch.setattr(factory, "get_settings", lambda: settings())
    monkeypatch.setitem(factory.REGISTRY["mail"], "smtp", "no_such_module:Nope")
    with pytest.raises(RuntimeError, match="not available"):
        factory.get_mailer()


def test_rerank_candidates_are_capped_at_15():
    import pytest
    from pydantic import ValidationError

    from responsible_rag.config import RerankSettings

    assert RerankSettings(candidates=15).candidates == 15
    with pytest.raises(ValidationError):
        RerankSettings(candidates=16)
