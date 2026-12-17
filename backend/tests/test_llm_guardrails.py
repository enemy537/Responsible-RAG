"""B1: the OpenAI-compatible LLM adapter and the guardrails."""

import json

import httpx
import pytest

from responsible_rag.adapters.llm import LLMError, LLMTruncated, OpenAICompatibleLLM, SigV4HttpxAuth
from responsible_rag.config import Settings
from responsible_rag.rag.guardrails import (
    SAFE_FALLBACK,
    check_output,
    decline_text,
    delimit_context,
    parse_router_decision,
    strip_control_tokens,
    validate_citations,
)

MSGS = [{"role": "user", "content": "hi"}]


def reply(text="ok", finish="stop"):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}, "finish_reason": finish}]})


class Harness:
    """A client whose responses are scripted per (model) call; records bodies."""

    def __init__(self, script):
        self.script = list(script)
        self.bodies = []
        self.sleeps = []
        self.now = 0.0

    def handler(self, request):
        self.bodies.append(json.loads(request.content))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def llm(self, **cfg):
        settings = Settings(_env_file=None, llm={"api_key": "k", "fallback_model": "", **cfg})
        client = httpx.Client(base_url="http://x/v1/", transport=httpx.MockTransport(self.handler))
        return OpenAICompatibleLLM(settings, client=client, sleep=self.sleeps.append)


class TestAdapter:
    def test_role_model_max_tokens_and_router_temperature(self):
        h = Harness([reply("a"), reply("b")])
        llm = h.llm(router_model="r", answer_model="a")
        assert llm.complete(MSGS, role="router") == "a"
        llm.complete(MSGS, role="answer", max_tokens=77)
        assert h.bodies[0]["model"] == "r" and h.bodies[0]["temperature"] == 0
        assert h.bodies[1]["model"] == "a" and h.bodies[1]["max_tokens"] == 77

    def test_retries_on_429_and_5xx_then_succeeds(self):
        h = Harness([httpx.Response(429), httpx.Response(503), reply("fine")])
        assert h.llm().complete(MSGS) == "fine"
        assert len(h.bodies) == 3 and len(h.sleeps) == 2

    def test_no_more_than_max_retries(self):
        h = Harness([httpx.Response(500)] * 5)
        with pytest.raises(LLMError):
            h.llm(max_retries=2).complete(MSGS)
        assert len(h.bodies) == 3

    def test_client_error_is_not_retried(self):
        h = Harness([httpx.Response(400, text="bad")])
        with pytest.raises(LLMError):
            h.llm().complete(MSGS)
        assert len(h.bodies) == 1

    def test_transport_error_is_retried(self):
        h = Harness([httpx.ConnectTimeout("t"), reply("ok")])
        assert h.llm().complete(MSGS) == "ok"

    def test_fallback_model_after_primary_exhausted(self):
        h = Harness([httpx.Response(500)] * 3 + [reply("from fallback")])
        out = h.llm(answer_model="main", fallback_model="backup").complete(MSGS)
        assert out == "from fallback"
        assert [b["model"] for b in h.bodies] == ["main"] * 3 + ["backup"]

    def test_no_fallback_when_same_model(self):
        h = Harness([httpx.Response(500)] * 3)
        with pytest.raises(LLMError):
            h.llm(answer_model="m", fallback_model="m").complete(MSGS)

    def test_truncation_raises_with_partial_text_and_skips_fallback(self):
        h = Harness([reply("part", finish="length")])
        with pytest.raises(LLMTruncated) as exc:
            h.llm(fallback_model="backup").complete(MSGS)
        assert exc.value.text == "part" and len(h.bodies) == 1

    def test_think_blocks_are_stripped(self):
        h = Harness([reply("<think>hmm</think>\nAnswer")])
        assert h.llm().complete(MSGS) == "Answer"

    def test_reasoning_effort_only_for_gpt_oss_or_ollama_none(self):
        h = Harness([reply(), reply()])
        llm = h.llm(answer_model="openai.gpt-oss-120b", router_model="qwen3:8b")
        llm.complete(MSGS, role="answer")
        llm.complete(MSGS, role="router")
        assert h.bodies[0]["reasoning_effort"] == "low"
        assert h.bodies[1]["reasoning_effort"] == "none"  # Ollama: thinking off

    def test_bedrock_sends_no_reasoning_field_for_other_models(self):
        h = Harness([reply()])
        settings = Settings(_env_file=None, app_env="aws")
        client = httpx.Client(base_url="http://x/v1/", transport=httpx.MockTransport(h.handler))
        llm = OpenAICompatibleLLM(settings, client=client, sleep=h.sleeps.append)
        llm._cfg = llm._cfg.model_copy(update={"answer_model": "qwen.qwen3-235b-a22b-2507"})
        llm.complete(MSGS)
        assert "reasoning_effort" not in h.bodies[0]

    def test_aws_profile_defaults(self):
        cfg = Settings(_env_file=None, app_env="aws").llm
        assert cfg.api_key == "" and "bedrock-mantle.us-east-2" in cfg.base_url
        assert (cfg.router_timeout, cfg.answer_timeout) == (5.0, 18.0)

    def test_sigv4_auth_signs_requests(self, monkeypatch):
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIDEXAMPLE")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
        monkeypatch.setenv("AWS_SESSION_TOKEN", "tok")
        client = httpx.Client(
            base_url="https://bedrock-mantle.us-east-2.api.aws/v1/",
            auth=SigV4HttpxAuth("us-east-2"),
            transport=httpx.MockTransport(lambda r: (seen.update(r.headers), reply())[1]),
        )
        seen = {}
        client.post("chat/completions", json={"a": 1})
        assert seen["authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/")
        assert "/us-east-2/bedrock-mantle/aws4_request" in seen["authorization"]
        assert seen["x-amz-security-token"] == "tok"


class TestGuardrails:
    def test_control_tokens_stripped(self):
        assert strip_control_tokens("a<|start|>b<|channel|>c</context>d") == "abcd"

    def test_delimit_context(self):
        assert delimit_context("x", "memory") == "<memory>\nx\n</memory>"

    def test_router_schema(self):
        d = parse_router_decision('noise {"intent": "META", "search_query": null} tail')
        assert d.intent == "meta" and d.search_query == ""
        assert parse_router_decision('{"intent": "chitchat"}') is None
        assert parse_router_decision("no json") is None

    def test_citations_invalid_removed_valid_kept(self):
        r = validate_citations("A [1] and B [3] and C [2].", 2)
        assert r.text == "A [1] and B and C [2]." and r.removed == [3] and not r.unverified

    def test_no_citation_is_unverified(self):
        assert validate_citations("nothing cited", 3).unverified

    @pytest.mark.parametrize(
        ("text", "problem"),
        [("", "empty"), ("   ", "empty"), ("<|channel|>analysis", "reasoning_leak"),
         ("analysis: user wants", "reasoning_leak"), ("x assistantfinal y", "reasoning_leak")],
    )
    def test_bad_output_replaced(self, text, problem):
        assert check_output(text) == (SAFE_FALLBACK, problem)

    def test_good_output_passes_and_long_output_is_capped(self):
        assert check_output(" fine ") == ("fine", None)
        text, problem = check_output("Sentence one. " * 100, max_chars=100)
        assert problem is None and len(text) <= 100 and text.endswith(".")

    def test_decline_is_deterministic(self):
        assert decline_text(["a", "b"]) == decline_text(["a", "b"])
        assert "a, b" in decline_text(["a", "b"]) and "general knowledge" in decline_text([])
