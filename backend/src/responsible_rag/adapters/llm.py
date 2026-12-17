"""One OpenAI-compatible chat client for every deploy (spec §4.2, §5, §8).

* AWS: Bedrock's OpenAI-compatible endpoint (``bedrock-mantle.<region>.api.aws/v1``),
  authenticated by SigV4 with the Lambda role's credentials, so no secret is stored.
* Local: Ollama's ``/v1`` (any non-empty ``api_key`` is sent as a Bearer token).

Per call: a hard time budget (shared by retries and the fallback model),
``max_tokens``, up to ``max_retries`` retries with jitter on 429/5xx/transport
errors, and one attempt on ``fallback_model`` when the primary model is exhausted.
"""

from __future__ import annotations

import logging
import random
import re
import time
from collections.abc import Callable, Generator
from contextvars import ContextVar
from typing import Any

import boto3
import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

from responsible_rag.adapters.ports import LLMRole, Message
from responsible_rag.config import Settings

logger = logging.getLogger(__name__)

SIGV4_SERVICE = "bedrock-mantle"
#: Share of the time budget the primary model may use when a fallback exists.
PRIMARY_SHARE = 0.6
_THINK_BLOCK = re.compile(r"<think>.*?</think>\s*", re.DOTALL)
_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


#: Per-request record of LLM calls (role, model, tokens, latency), for turn traces.
#: ``begin_call_log()`` starts a fresh list; adapters append to it when one is active.
_CALL_LOG: ContextVar[list[dict] | None] = ContextVar("llm_call_log", default=None)
_LAST_USAGE: ContextVar[dict | None] = ContextVar("llm_last_usage", default=None)


def begin_call_log() -> list[dict]:
    """Start recording this request's LLM calls; returns the live list."""
    log: list[dict] = []
    _CALL_LOG.set(log)
    return log


class LLMError(RuntimeError):
    """The model could not produce a reply within budget (after retries/fallback)."""


class LLMTruncated(LLMError):
    """The reply hit ``max_tokens``. ``text`` holds the partial output."""

    def __init__(self, text: str) -> None:
        super().__init__("LLM output truncated at max_tokens")
        self.text = text


class SigV4HttpxAuth(httpx.Auth):
    """Sign each request with the ambient AWS credentials (role, env or profile)."""

    requires_request_body = True

    def __init__(self, region: str, service: str = SIGV4_SERVICE) -> None:
        self._region = region
        self._service = service
        self._session = boto3.Session()

    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response, None]:
        credentials = self._session.get_credentials()
        if credentials is None:
            raise LLMError("No AWS credentials available to sign the LLM request")
        aws = AWSRequest(
            method=request.method,
            url=str(request.url),
            data=request.content,
            headers={"Content-Type": request.headers.get("content-type", "application/json")},
        )
        SigV4Auth(credentials.get_frozen_credentials(), self._service, self._region).add_auth(aws)
        for name, value in aws.headers.items():
            request.headers[name] = value
        yield request


class OpenAICompatibleLLM:
    """Implements :class:`responsible_rag.adapters.ports.LLM`."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cfg = settings.llm
        self._sleep = sleep
        self._clock = clock
        self._bedrock = not self._cfg.api_key  # no key: SigV4 with the role's credentials
        if client is not None:
            self._client = client
        else:
            auth = SigV4HttpxAuth(self._cfg.aws_region) if self._bedrock else None
            headers = {} if self._bedrock else {"Authorization": f"Bearer {self._cfg.api_key}"}
            self._client = httpx.Client(
                base_url=self._cfg.base_url.rstrip("/") + "/", auth=auth, headers=headers
            )

    # ── public API ───────────────────────────────────────────────────────────

    def complete(
        self,
        messages: list[Message],
        *,
        role: LLMRole = "answer",
        max_tokens: int | None = None,
        timeout: float | None = None,
    ) -> str:
        cfg = self._cfg
        model = getattr(cfg, f"{role}_model")
        max_tokens = max_tokens or getattr(cfg, f"{role}_max_tokens")
        budget = timeout or getattr(cfg, f"{role}_timeout")
        temperature = 0.0 if role == "router" else cfg.temperature
        fallback = cfg.fallback_model if cfg.fallback_model and cfg.fallback_model != model else ""

        start = self._clock()
        _LAST_USAGE.set(None)
        try:
            return self._complete(messages, model, fallback, max_tokens, temperature, start, budget)
        finally:
            self._log_call(role, model, start)

    def _log_call(self, role: str, model: str, start: float) -> None:
        log = _CALL_LOG.get()
        if log is None:
            return
        usage = _LAST_USAGE.get() or {}
        used = usage.get("model", model)
        log.append(
            {
                "role": role,
                "model": used,
                "fallback_used": used != model,
                "tokens_in": usage.get("tokens_in", 0),
                "tokens_out": usage.get("tokens_out", 0),
                "latency_ms": round((self._clock() - start) * 1000),
            }
        )

    def _complete(
        self,
        messages: list[Message],
        model: str,
        fallback: str,
        max_tokens: int,
        temperature: float,
        start: float,
        budget: float,
    ) -> str:
        end = start + budget
        primary_end = start + budget * PRIMARY_SHARE if fallback else end
        try:
            return self._call_with_retries(model, messages, max_tokens, temperature, primary_end)
        except LLMTruncated:
            raise
        except LLMError as exc:
            if not fallback:
                raise
            logger.warning("LLM %s failed (%s); falling back to %s", model, exc, fallback)
            return self._call_with_retries(fallback, messages, max_tokens, temperature, end)

    # ── internals ────────────────────────────────────────────────────────────

    def _call_with_retries(
        self, model: str, messages: list[Message], max_tokens: int, temperature: float, deadline: float
    ) -> str:
        last: Exception | None = None
        for attempt in range(self._cfg.max_retries + 1):
            remaining = deadline - self._clock()
            if remaining <= 0.05:
                break
            try:
                return self._post(model, messages, max_tokens, temperature, remaining)
            except (httpx.TransportError, _Retryable) as exc:  # includes timeouts
                last = exc
                logger.warning("LLM %s attempt %d failed: %s", model, attempt + 1, exc)
                delay = min(random.uniform(0, 0.4 * 2**attempt), max(deadline - self._clock(), 0))
                self._sleep(delay)
        raise LLMError(f"{model} unavailable: {last or 'time budget exhausted'}")

    def _post(
        self, model: str, messages: list[Message], max_tokens: int, temperature: float, timeout: float
    ) -> str:
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        effort = self._reasoning_effort(model)
        if effort:
            body["reasoning_effort"] = effort
        response = self._client.post("chat/completions", json=body, timeout=timeout)
        if response.status_code in _RETRYABLE_STATUS:
            raise _Retryable(f"HTTP {response.status_code}")
        if response.status_code >= 400:
            raise LLMError(f"{model}: HTTP {response.status_code} {response.text[:200]}")
        payload = response.json()
        usage = payload.get("usage") or {}
        _LAST_USAGE.set(
            {
                "model": model,
                "tokens_in": int(usage.get("prompt_tokens") or 0),
                "tokens_out": int(usage.get("completion_tokens") or 0),
            }
        )
        choice = payload["choices"][0]
        text = _THINK_BLOCK.sub("", choice.get("message", {}).get("content") or "").strip()
        if choice.get("finish_reason") == "length":
            raise LLMTruncated(text)
        return text

    def _reasoning_effort(self, model: str) -> str:
        if "gpt-oss" in model:
            return self._cfg.reasoning_effort
        # Ollama: disable Qwen3 thinking; Bedrock's other models take no such field.
        return "" if self._bedrock else "none"


class _Retryable(Exception):
    pass
