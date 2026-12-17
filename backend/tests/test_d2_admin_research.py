"""D2: turn traces, consent-gated turn review, admin seeding, SSM secrets, origin check, mailers."""

import json
import time

import boto3
import httpx
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from responsible_rag.adapters.llm import OpenAICompatibleLLM, begin_call_log
from responsible_rag.adapters.mail import SesMailer, SmtpMailer
from responsible_rag.api import create_app
from responsible_rag.api import secrets as secrets_module
from responsible_rag.api.services.auth_service import create_token, decode_token
from responsible_rag.api.services.chat_service import ChatService, ChatTurn
from responsible_rag.config import Settings, get_settings
from responsible_rag.data import schema
from responsible_rag.data.alert_events import alerts_from_event
from responsible_rag.data.client import get_table
from responsible_rag.data.conversations import ConversationRepository, MessageRepository
from responsible_rag.data.users import UserRepository
from responsible_rag.rag.retrieval import ScoredDocument
from tests.test_rag_chain_routing import build_chain, make_doc

# ── Trace produced by the chain ───────────────────────────────────────────────


def _scored(doc, dense=0.71, rerank=0.93):
    return ScoredDocument(doc, rerank, dense, True)


def _chain_with(docs, answer, dropped=2):
    chain, retriever, model = build_chain(docs)
    retriever.retrieve_with_stats = lambda q: ([_scored(d) for d in docs], dropped)
    model.answer = answer
    return chain


def test_chain_trace_records_scores_citations_and_stages():
    docs = [make_doc("A", "alpha text", "s1"), make_doc("B", "beta text", "s2")]
    trace = _chain_with(docs, "Alpha says so [1].").invoke("What is alpha?", "profile").trace
    assert trace.question == "What is alpha?" and trace.intent == "question"
    assert [c.source_id for c in trace.retrieved] == ["s1", "s2"]
    assert [c.cited for c in trace.retrieved] == [True, False]
    assert trace.retrieved[0].dense_score == 0.71 and trace.retrieved[0].rerank_score == 0.93
    assert trace.retrieved[0].text == "alpha text"
    assert trace.dropped == 2
    assert set(trace.latency_ms) == {"route", "retrieve", "answer", "total"}
    assert trace.guardrails["declined"] is False and trace.guardrails["unverified"] is False
    assert trace.to_dict()["models"]["answer"]


def test_chain_trace_flags_declined_unverified_and_removed_citations():
    declined = _chain_with([], "x").invoke("What is alpha?", "p").trace
    assert declined.guardrails["declined"] is True and declined.retrieved == []

    docs = [make_doc("A", "alpha", "s1")]
    unverified = _chain_with(docs, "No citation here.").invoke("q?", "p").trace
    assert unverified.guardrails["unverified"] is True
    removed = _chain_with(docs, "Cited [1] and bogus [9].").invoke("q?", "p").trace
    assert removed.guardrails["citations_removed"] is True and removed.retrieved[0].cited


def test_llm_call_log_collects_tokens_models_and_fallback():
    def handler(request):
        if json.loads(request.content)["model"] == "primary":
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5},
            },
        )

    settings = Settings(
        _env_file=None,
        llm={"api_key": "k", "answer_model": "primary", "fallback_model": "backup", "max_retries": 0},
    )
    client = httpx.Client(base_url="http://x/v1/", transport=httpx.MockTransport(handler))
    llm = OpenAICompatibleLLM(settings, client=client, sleep=lambda s: None)
    log = begin_call_log()
    llm.complete([{"role": "user", "content": "hi"}], role="answer")
    [call] = log
    assert call["model"] == "backup" and call["fallback_used"] is True
    assert (call["tokens_in"], call["tokens_out"]) == (12, 5)


# ── ChatService persists the trace ────────────────────────────────────────────


def test_finish_turn_stores_trace_and_owner_on_the_assistant_message():
    class Messages:
        def __init__(self):
            self.docs = []

        def add(self, doc, *, ttl_seconds=None):
            self.docs.append(doc)
            return "m1"

        def recent_for_conversation(self, cid, limit=8):
            return []

    class Conversations:
        def record_turn(self, *a, **k):
            pass

    class Agent:
        def summarise(self, *_):
            return ""

        def extract_facts(self, *_):
            return []

    messages = Messages()
    service = ChatService(
        conversations=Conversations(), messages=messages, profiles=None, feedback=None,
        memory_agent=Agent(),
    )
    turn = ChatTurn(user_id="u1", conversation_id="c1", memory={}, memory_context="", prior_message_count=0)
    service.finish_turn(turn, question="q", answer="a", citations=[], trace={"intent": "question"})
    assert messages.docs[0]["trace"] == {"intent": "question"} and messages.docs[0]["user_id"] == "u1"


# ── Turn review: consent gate, filters, cursor ────────────────────────────────

ADMIN = {"Authorization": "Bearer " + create_token({"sub": "admin-id", "role": "admin"})}


def _trace(question, *, source="s1", model="m-answer", declined=False):
    return {
        "question": question,
        "intent": "question",
        "search_query": "rewritten " + question,
        "retrieved": [
            {"source_id": source, "title": "Paper", "text": "chunk body", "dense_score": 0.7,
             "rerank_score": 0.9, "cited": True}
        ],
        "dropped": 1,
        "models": {"router": "m-router", "answer": model, "fallback_used": False},
        "tokens_in": 10, "tokens_out": 4,
        "latency_ms": {"total": 120},
        "guardrails": {"declined": declined, "citations_removed": False, "unverified": False,
                       "truncated": False, "fallback_used": False, "output_replaced": False,
                       "error_code": None},
    }


@pytest.fixture()
def world(ddb):
    users = UserRepository(get_table(schema.USERS))
    messages = MessageRepository(get_table(schema.MESSAGES))
    profile = {"profile_mode": "full", "age_range": "65+", "preferred_name": "P"}
    yes = users.insert({"email": "yes@x.org", "consent": {"research_data_consent": True},
                        "profile": profile})
    no = users.insert({"email": "no@x.org", "consent": {"research_data_consent": False},
                       "profile": profile})
    ids = {}
    for tag, user, kwargs in [
        ("yes", yes, {}),
        ("no", no, {"source": "s2", "model": "m-other", "declined": True}),
    ]:
        ids[tag] = messages.add(
            {"conversation_id": f"conv-{tag}", "role": "assistant", "content": f"answer {tag}",
             "citations": [],
             "created_at": "2026-12-10T10:00:00+00:00" if tag == "no" else "2026-12-11T10:00:00+00:00",
             "user_id": user["user_id"], "trace": _trace(f"question {tag}", **kwargs)}
        )
    messages.add({"conversation_id": "conv-yes", "role": "user", "content": "plain", "citations": []})
    with TestClient(create_app()) as client:
        yield client, ids


def _ids(response):
    return [t["message_id"] for t in response.json()["turns"]]


def test_admin_sees_full_turn_regardless_of_consent(world):
    client, ids = world
    body = client.get("/api/v1/admin/turns", headers=ADMIN).json()
    by_id = {t["message_id"]: t for t in body["turns"]}
    assert [t["message_id"] for t in body["turns"]] == [ids["yes"], ids["no"]]  # newest first
    consenting, other = by_id[ids["yes"]], by_id[ids["no"]]
    assert consenting["research_data_consent"] is True and other["research_data_consent"] is False
    assert (consenting["question"], consenting["answer"]) == ("question yes", "answer yes")
    assert other["question"] and other["answer"]  # shown without consent too
    assert "content_redacted" not in other
    assert other["flags"] == ["declined"] and other["tokens_in"] == 10
    assert "@" not in json.dumps(body)


def test_turn_detail_numbers_chunks_for_citations(world):
    client, ids = world
    shown = client.get(f"/api/v1/admin/turns/{ids['yes']}", headers=ADMIN).json()
    assert shown["retrieved"][0]["text"] == "chunk body" and shown["search_query"].startswith("rewritten")
    other = client.get(f"/api/v1/admin/turns/{ids['no']}", headers=ADMIN).json()
    chunk = other["retrieved"][0]
    assert chunk["number"] == 1 and chunk["text"] and chunk["rerank_score"] == 0.9 and chunk["cited"] is True
    assert {"question", "answer", "search_query"} <= set(other)
    # Demographic profile: only with research consent, and never the preferred name.
    assert shown["profile"]["age_range"] == "65+" and "preferred_name" not in shown["profile"]
    assert other["profile"] is None
    assert client.get("/api/v1/admin/turns/nope", headers=ADMIN).status_code == 404


def test_turn_filters_and_cursor(world):
    client, ids = world

    def get(**params):
        return client.get("/api/v1/admin/turns", params=params, headers=ADMIN)

    assert _ids(get(flag="declined")) == [ids["no"]]
    assert _ids(get(source_id="s1")) == [ids["yes"]]
    assert _ids(get(model="m-other")) == [ids["no"]]
    assert _ids(get(date_from="2026-12-11")) == [ids["yes"]]
    assert _ids(get(date_to="2026-12-10")) == [ids["no"]]
    first = get(limit=1).json()
    assert first["next_cursor"] and len(first["turns"]) == 1
    second = get(limit=1, cursor=first["next_cursor"]).json()
    assert second["next_cursor"] is None and second["turns"][0]["message_id"] == ids["no"]
    assert get(cursor="zzz").status_code == 400


def test_turn_summary_counts_every_turn_in_range(world):
    client, _ = world

    def summary(**params):
        return client.get("/api/v1/admin/turns/summary", params=params, headers=ADMIN).json()

    assert summary() == {"total": 2, "flagged": 1, "by_flag": {"declined": 1}}
    assert summary(date_from="2026-12-11") == {"total": 1, "flagged": 0, "by_flag": {}}
    assert client.get("/api/v1/admin/turns/summary").status_code == 401


def test_turns_require_admin(world):
    client, _ = world
    assert client.get("/api/v1/admin/turns").status_code == 401
    user = {"Authorization": "Bearer " + create_token({"sub": "u", "role": "user"})}
    assert client.get("/api/v1/admin/turns", headers=user).status_code == 403


def test_expired_turns_are_hidden(world):
    client, _ = world
    MessageRepository(get_table(schema.MESSAGES)).add(
        {"conversation_id": "conv-x", "role": "assistant", "content": "a", "user_id": "z",
         "trace": _trace("gone")},
        ttl_seconds=-5,
    )
    assert len(client.get("/api/v1/admin/turns", headers=ADMIN).json()["turns"]) == 2


# ── Admin account, reset TTL, anonymous feedback, user list, feedback list ───


@pytest.fixture()
def app_client(ddb):
    with TestClient(create_app()) as client:
        yield client


def test_admin_is_a_seeded_bcrypt_user(app_client, monkeypatch):
    auth = get_settings().auth
    monkeypatch.setattr(auth, "admin_email", "root@x.org")
    monkeypatch.setattr(auth, "admin_password", "s3cret-admin")
    for path in ("/api/v1/auth/login", "/api/v1/auth/admin/login"):
        resp = app_client.post(path, json={"email": "root@x.org", "password": "s3cret-admin"})
        assert resp.status_code == 200, path
    token = resp.json()["access_token"]
    claims = decode_token(token)
    user = UserRepository(get_table(schema.USERS)).get_by_email("root@x.org")
    assert claims["role"] == "admin" and claims["sub"] == user["user_id"]
    assert user["hashed_password"].startswith("$2") and user["hashed_password"] != "s3cret-admin"
    me = app_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["role"] == "admin" and me["id"] == user["user_id"]
    bad = app_client.post("/api/v1/auth/admin/login", json={"email": "root@x.org", "password": "no"})
    assert bad.status_code == 401
    shortcut = app_client.post("/api/v1/auth/login", json={"email": "admin", "password": "s3cret-admin"})
    assert shortcut.status_code == 200


def test_admin_not_seeded_without_a_password(app_client, monkeypatch):
    monkeypatch.setattr(get_settings().auth, "admin_password", "")
    resp = app_client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "x"})
    assert resp.status_code == 401


def test_reset_token_lives_one_hour_as_the_email_says(app_client, monkeypatch):
    sent = []

    class Mailer:
        def send(self, *args, **kwargs):
            sent.append(args)

    monkeypatch.setattr("responsible_rag.api.services.auth_service.get_mailer", lambda: Mailer())
    UserRepository(get_table(schema.USERS)).insert(
        {"email": "r@x.org", "provider": "email", "verified": True}
    )
    url = app_client.post("/api/v1/auth/forgot-password", json={"email": "r@x.org"}).json()["dev_reset_url"]
    claims = decode_token(url.split("token=")[1])
    assert 3500 < claims["exp"] - time.time() <= 3600
    assert "1 hour" in sent[0][2]


def test_feedback_is_accepted_anonymously_and_listed_for_admins(app_client):
    anon = app_client.post(
        "/api/v1/feedback", json={"feedback_type": "general", "subject": "s", "message": "hello"}
    )
    assert anon.status_code == 200
    user = {"Authorization": "Bearer " + create_token({"sub": "u-1", "role": "user"})}
    app_client.post(
        "/api/v1/feedback/message",
        json={"conversation_id": "c", "message_id": "m", "rating": "up"},
        headers=user,
    )
    page = app_client.get("/api/v1/admin/feedback", params={"limit": 1}, headers=ADMIN).json()
    assert len(page["feedback"]) == 1 and page["next_cursor"]
    rest = app_client.get(
        "/api/v1/admin/feedback", params={"cursor": page["next_cursor"]}, headers=ADMIN
    ).json()
    everything = page["feedback"] + rest["feedback"]
    assert {f.get("user_id") for f in everything} == {None, "u-1"}
    assert everything[0]["feedback_id"] > everything[1]["feedback_id"]  # newest first


def test_admin_user_list_makes_no_per_user_queries(app_client, monkeypatch):
    users = UserRepository(get_table(schema.USERS))
    conversations = ConversationRepository(get_table(schema.CONVERSATIONS))
    first = users.insert({"email": "a@x.org", "created_at": "1"})
    users.insert({"email": "b@x.org", "created_at": "2"})
    conversations.create(
        {"user_id": first["user_id"], "title": "t", "message_count": 4, "created_at": "1", "updated_at": "1"}
    )

    def boom(self, *_):
        raise AssertionError("per-user query")

    monkeypatch.setattr(ConversationRepository, "count_for_user", boom)
    monkeypatch.setattr(ConversationRepository, "sum_message_count_for_user", boom)
    listed = {u["email"]: u for u in app_client.get("/api/v1/admin/users", headers=ADMIN).json()}
    assert listed["a@x.org"]["conversation_count"] == 1 and listed["a@x.org"]["message_count"] == 4
    assert listed["b@x.org"]["conversation_count"] == 0


# ── Alerts writers ────────────────────────────────────────────────────────────


def test_alerts_from_budget_alarm_and_dlq_events():
    event = {
        "Records": [
            {"EventSource": "aws:sns", "Sns": {"Subject": "AWS Budgets: over $25", "Message": "Budget"}},
            {"EventSource": "aws:sns", "Sns": {"Message": json.dumps(
                {"AlarmName": "api-5xx", "NewStateValue": "ALARM", "NewStateReason": "too many"})}},
            {"eventSource": "aws:sqs", "eventSourceARN": "arn:aws:sqs:us-east-2:1:ingest-dlq", "body": "{}"},
        ]
    }
    kinds = [(a["type"], a["severity"]) for a in alerts_from_event(event)]
    assert kinds == [("budget", "warning"), ("alarm", "critical"), ("dlq", "critical")]


def test_alerts_handler_and_ingest_failure_write_alerts(ddb):
    from lambdas.alerts_handler import handler
    from responsible_rag.api.deps import get_alert_repository, get_source_repository
    from responsible_rag.api.services.source_service import SourceService

    out = handler({"Records": [{"eventSource": "aws:sqs", "eventSourceARN": "a:b:q", "body": "boom"}]})
    assert out == {"written": 1}
    sources = get_source_repository()
    source = sources.create({"title": "t"})
    SourceService(catalog=sources, alerts=get_alert_repository()).fail_source(
        source["source_id"], "bad pdf"
    )
    assert sorted(a["type"] for a in get_alert_repository().list_recent()) == ["dlq", "ingest"]


# ── SSM secrets and the origin check (AWS mode) ───────────────────────────────


@pytest.fixture()
def aws_env(monkeypatch):
    monkeypatch.setenv("APP_ENV", "aws")
    monkeypatch.setenv("SSM_PREFIX", "/rr")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    get_settings.cache_clear()
    secrets_module.reset_cache()
    with mock_aws():
        yield boto3.client("ssm", region_name="us-east-2")
    get_settings.cache_clear()
    secrets_module.reset_cache()


def _put(ssm, **params):
    for name, value in params.items():
        ssm.put_parameter(Name=f"/rr/{name}", Value=value, Type="SecureString")


def test_auth_secrets_come_from_ssm_in_aws_mode(aws_env):
    _put(aws_env, jwt_secret="from-ssm", google_client_id="gid", google_client_secret="gsec",
         admin_password="adm", origin_verify="o")
    auth = secrets_module.auth_settings()
    assert (auth.jwt_secret, auth.google_client_id, auth.google_client_secret, auth.admin_password) == (
        "from-ssm", "gid", "gsec", "adm")
    assert decode_token(create_token({"sub": "x"}))["sub"] == "x"


def test_ssm_is_read_once_per_process(aws_env):
    _put(aws_env, jwt_secret="first")
    assert secrets_module.auth_settings().jwt_secret == "first"
    aws_env.put_parameter(Name="/rr/jwt_secret", Value="second", Type="SecureString", Overwrite=True)
    assert secrets_module.auth_settings().jwt_secret == "first"


def test_missing_or_placeholder_jwt_secret_fails_closed(aws_env):
    _put(aws_env, jwt_secret="CHANGE_ME")
    with pytest.raises(RuntimeError):
        secrets_module.auth_settings()


def test_local_mode_ignores_ssm(monkeypatch):
    monkeypatch.delenv("SSM_PREFIX", raising=False)
    secrets_module.reset_cache()
    assert secrets_module.auth_settings() is get_settings().auth


def test_origin_header_is_enforced_in_aws_mode_only(aws_env, monkeypatch):
    _put(aws_env, jwt_secret="s", origin_verify="let-me-in")
    client = TestClient(create_app())
    path = "/api/v1/health"
    assert client.get(path).status_code == 403
    assert client.get(path, headers={"x-origin-verify": "wrong"}).status_code == 403
    assert client.get(path, headers={"x-origin-verify": "let-me-in"}).status_code != 403

    monkeypatch.setenv("APP_ENV", "local")
    get_settings.cache_clear()
    assert TestClient(create_app()).get(path).status_code != 403


def test_origin_check_fails_closed_when_secret_unset(aws_env):
    _put(aws_env, jwt_secret="s", origin_verify="CHANGE_ME")
    response = TestClient(create_app()).get("/api/v1/health", headers={"x-origin-verify": ""})
    assert response.status_code == 403


# ── Mailers ───────────────────────────────────────────────────────────────────


def test_smtp_mailer_sends_multipart_through_the_configured_host(monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            sent.update(host=host, port=port)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def send_message(self, msg):
            sent["msg"] = msg

    monkeypatch.setattr("responsible_rag.adapters.mail.smtplib.SMTP", FakeSMTP)
    settings = Settings(_env_file=None, mail={"smtp_host": "mailpit", "from_address": "no-reply@x.org"})
    SmtpMailer(settings).send("to@x.org", "Subj", "plain", "<b>html</b>")
    msg = sent["msg"]
    assert (sent["host"], sent["port"]) == ("mailpit", 1025)
    assert msg["To"] == "to@x.org" and msg["From"] == "no-reply@x.org" and msg["Subject"] == "Subj"
    assert msg.get_body(("plain",)).get_content().strip() == "plain"
    assert "<b>html</b>" in msg.get_body(("html",)).get_content()


def test_ses_mailer_calls_sesv2_send_email():
    calls = []

    class Client:
        def send_email(self, **kwargs):
            calls.append(kwargs)

    settings = Settings(_env_file=None, mail={"provider": "ses", "from_address": "no-reply@x.org"})
    SesMailer(settings, client=Client()).send("to@x.org", "Subj", "plain", "<b>h</b>")
    [call] = calls
    assert call["FromEmailAddress"] == "no-reply@x.org"
    assert call["Destination"] == {"ToAddresses": ["to@x.org"]}
    simple = call["Content"]["Simple"]
    assert simple["Subject"]["Data"] == "Subj"
    assert simple["Body"]["Text"]["Data"] == "plain" and simple["Body"]["Html"]["Data"] == "<b>h</b>"


def test_mailer_registry_names_resolve():
    from responsible_rag.adapters.factory import REGISTRY

    assert REGISTRY["mail"]["smtp"].endswith("adapters.mail:SmtpMailer")
    assert REGISTRY["mail"]["ses"].endswith("adapters.mail:SesMailer")


# ── Research export ───────────────────────────────────────────────────────────


def test_research_export_only_includes_consenting_users_and_no_emails(ddb):
    from responsible_rag.data import research_export as rx

    users = UserRepository(get_table(schema.USERS))
    conversations = ConversationRepository(get_table(schema.CONVERSATIONS))
    messages = MessageRepository(get_table(schema.MESSAGES))
    yes = users.insert({"email": "yes@x.org", "consent": {"research_data_consent": True},
                        "profile": {"profile_mode": "full", "age_range": "25-34", "preferred_name": "Y"}})
    no = users.insert({"email": "no@x.org", "consent": {"research_data_consent": False}})
    for user in (yes, no):
        conv = conversations.create({"user_id": user["user_id"], "title": "t", "created_at": "1", "updated_at": "1"})
        messages.add({"conversation_id": conv["conversation_id"], "role": "user", "content": "hello",
                      "citations": [{"source_id": "s1"}]})
    consenting = rx.consenting_users(rx.all_users(), with_profile=True)
    records = list(rx.from_dynamodb(consenting))
    assert [r["user_id"] for r in records] == [yes["user_id"]]
    assert records[0]["profile"] == {"age_range": "25-34"}
    assert records[0]["messages"][0]["citations"] == ["s1"]
    assert "@" not in json.dumps(records)
