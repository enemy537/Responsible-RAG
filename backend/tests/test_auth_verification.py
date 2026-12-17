"""
test_auth_verification.py — email verification flow
=====================================================
Register / verify / resend / login against an in-memory user repository,
with SMTP replaced by a recorder so nothing leaves the process.
"""



from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from responsible_rag.api.services.auth_service import create_token, decode_token, hash_password
from responsible_rag.config import get_settings

_FRONTEND = "http://frontend.test"
_PASSWORD = "s3cret-pass"


class FakeUserRepository:
    """Just enough of UserRepository for the auth routes."""

    def __init__(self) -> None:
        self.docs: dict[str, dict] = {}

    def get_by_email(self, email, *, provider=None, reset_token=None):
        doc = self.docs.get(email)
        if doc is None or (provider is not None and doc.get("provider") != provider):
            return None
        return dict(doc)

    def insert(self, doc):
        self.docs[doc["email"]] = {"user_id": f"id-{len(self.docs)}", **doc}
        return dict(self.docs[doc["email"]])

    def update_by_email(self, email, fields):
        doc = self.docs.get(email)
        if doc is not None:
            doc.update(fields)
        return doc is not None

    def consume_verification(self, email, jti):
        doc = self.docs.get(email)
        if doc is None or doc.get("verification_jti") != jti or doc.get("verified"):
            return False
        doc.update(verified=True, verification_jti=None)
        return True


class MailRecorder:
    """Stand-in for the Mailer port that records what would be delivered."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.fail = False

    def send(self, to, subject, text, html=None):
        if self.fail:
            raise ConnectionRefusedError("smtp down")
        self.sent.append((to, text))


@pytest.fixture()
def settings(monkeypatch):
    """Isolate from the developer's .env: local mode, known frontend URL."""
    s = get_settings()
    monkeypatch.setattr(s, "frontend_url", _FRONTEND)
    monkeypatch.setattr(s, "app_env", "local")
    return s


@pytest.fixture()
def smtp(monkeypatch):
    recorder = MailRecorder()
    monkeypatch.setattr("responsible_rag.api.services.auth_service.get_mailer", lambda: recorder)
    return recorder


@pytest.fixture()
def users():
    return FakeUserRepository()


@pytest.fixture()
def client(settings, smtp, users):
    from responsible_rag.api import create_app
    from responsible_rag.api.deps import (
        get_profile_generator,
        get_rag_chain,
        get_user_repository,
    )

    app = create_app()
    app.dependency_overrides[get_rag_chain] = lambda: MagicMock()
    app.dependency_overrides[get_profile_generator] = lambda: MagicMock()
    app.dependency_overrides[get_user_repository] = lambda: users

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


def _register(client, email="new@test.com"):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": _PASSWORD, "name": "New"},
    )


def _token_from(url: str) -> str:
    return parse_qs(urlparse(url).query)["token"][0]


def _verify(client, token):
    return client.post("/api/v1/auth/verify-email", json={"token": token})


def _resend(client, email="new@test.com"):
    return client.post("/api/v1/auth/resend-verification", json={"email": email})


def _expire_cooldown(users, email="new@test.com"):
    past = (datetime.now(UTC) - timedelta(seconds=61)).isoformat()
    users.docs[email]["verification_sent_at"] = past


# ── Register ──────────────────────────────────────────────────────────────────


class TestRegister:
    def test_local_mode_sends_and_returns_frontend_dev_link(self, client, users, smtp):
        resp = _register(client)
        assert resp.status_code == 201
        body = resp.json()
        assert body["email"] == "new@test.com"
        assert body["email_sent"] is True
        assert body["dev_verify_url"].startswith(f"{_FRONTEND}/auth/verify-email?token=")
        doc = users.docs["new@test.com"]
        assert doc["verified"] is False
        assert doc["verification_jti"]
        assert doc["verification_sent_at"]
        [(to, message)] = smtp.sent
        assert to == "new@test.com"
        assert f"{_FRONTEND}/auth/verify-email?token=" in message
        assert "1 hour" in message

    def test_mail_failure_is_reported(self, client, smtp, users):
        smtp.fail = True
        resp = _register(client)
        assert resp.status_code == 201
        assert resp.json()["email_sent"] is False
        assert "new@test.com" in users.docs

    def test_duplicate_email_conflicts(self, client):
        _register(client)
        assert _register(client).status_code == 409


# ── Verify ────────────────────────────────────────────────────────────────────


class TestVerify:
    def test_success_signs_in_and_consumes_token(self, client, users):
        token = _token_from(_register(client).json()["dev_verify_url"])
        resp = _verify(client, token)
        assert resp.status_code == 200
        body = resp.json()
        assert body["token_type"] == "bearer"
        assert body["onboarding"] is True
        claims = decode_token(body["access_token"])
        assert claims["sub"] == users.docs["new@test.com"]["user_id"]
        assert claims["role"] == "user"
        assert claims["onboarding"] is True
        doc = users.docs["new@test.com"]
        assert doc["verified"] is True
        assert doc["verification_jti"] is None

    def test_reused_token_is_invalid(self, client):
        token = _token_from(_register(client).json()["dev_verify_url"])
        assert _verify(client, token).status_code == 200
        resp = _verify(client, token)
        assert resp.status_code == 400
        assert resp.json()["code"] == "verification_invalid"

    def test_token_superseded_by_resend_is_invalid(self, client, users):
        old = _token_from(_register(client).json()["dev_verify_url"])
        _expire_cooldown(users)
        new = _token_from(_resend(client).json()["dev_verify_url"])
        resp = _verify(client, old)
        assert resp.status_code == 400
        assert resp.json()["code"] == "verification_invalid"
        assert _verify(client, new).status_code == 200

    def test_expired_token(self, client, users):
        _register(client)
        jti = users.docs["new@test.com"]["verification_jti"]
        token = create_token(
            {"sub": "new@test.com", "purpose": "verify", "jti": jti}, expires_delta=-10
        )
        resp = _verify(client, token)
        assert resp.status_code == 400
        assert resp.json()["code"] == "verification_expired"

    @pytest.mark.parametrize(
        "token",
        [
            "not-a-jwt",
            create_token({"sub": "new@test.com", "purpose": "reset", "jti": "x"}),
        ],
    )
    def test_garbage_or_wrong_purpose_is_invalid(self, client, token):
        _register(client)
        resp = _verify(client, token)
        assert resp.status_code == 400
        assert resp.json()["code"] == "verification_invalid"

    def test_already_verified(self, client, users):
        token = _token_from(_register(client).json()["dev_verify_url"])
        users.docs["new@test.com"]["verified"] = True  # e.g. verified by an admin
        resp = _verify(client, token)
        assert resp.status_code == 409
        assert resp.json()["code"] == "already_verified"

    def test_legacy_get_redirects_to_frontend(self, client):
        resp = client.get(
            "/api/v1/auth/verify-email", params={"token": "abc.def"}, follow_redirects=False
        )
        assert resp.status_code == 307
        assert resp.headers["location"] == f"{_FRONTEND}/auth/verify-email?token=abc.def"


# ── Resend ────────────────────────────────────────────────────────────────────


class TestResend:
    @pytest.mark.parametrize("email", ["ghost@test.com", "verified@test.com", "g@test.com"])
    def test_generic_response_without_side_effects(self, client, users, email):
        users.insert({"email": "verified@test.com", "provider": "email", "verified": True})
        users.insert({"email": "g@test.com", "provider": "google", "verified": True})
        resp = _resend(client, email)
        assert resp.status_code == 200
        assert resp.json() == {
            "message": resp.json()["message"],
            "cooldown_seconds": 60,
        }
        assert "verification_jti" not in users.docs.get(email, {})

    def test_cooldown(self, client):
        _register(client)
        resp = _resend(client)
        assert resp.status_code == 429
        body = resp.json()
        assert body["code"] == "resend_cooldown"
        assert "seconds" in body["detail"]

    def test_after_cooldown_issues_new_token(self, client, users):
        _register(client)
        old_jti = users.docs["new@test.com"]["verification_jti"]
        _expire_cooldown(users)
        resp = _resend(client)
        assert resp.status_code == 200
        assert resp.json()["cooldown_seconds"] == 60
        assert resp.json()["dev_verify_url"].startswith(f"{_FRONTEND}/auth/verify-email")
        assert users.docs["new@test.com"]["verification_jti"] != old_jti


# ── Login ─────────────────────────────────────────────────────────────────────


class TestLogin:
    def _login(self, client, password=_PASSWORD):
        return client.post(
            "/api/v1/auth/login", json={"email": "new@test.com", "password": password}
        )

    def test_unverified_user_gets_code(self, client):
        _register(client)
        resp = self._login(client)
        assert resp.status_code == 401
        assert resp.json()["code"] == "email_not_verified"

    def test_unverified_wrong_password_does_not_leak(self, client):
        _register(client)
        resp = self._login(client, password="wrong")
        assert resp.status_code == 401
        assert "code" not in resp.json()

    def test_verified_user_logs_in(self, client, users):
        users.insert(
            {
                "email": "new@test.com",
                "provider": "email",
                "role": "user",
                "verified": True,
                "onboarding_completed": True,
                "hashed_password": hash_password(_PASSWORD),
            }
        )
        resp = self._login(client)
        assert resp.status_code == 200
        assert decode_token(resp.json()["access_token"])["onboarding"] is False


# ── Password reset ────────────────────────────────────────────────────────────


class TestResetPassword:
    def _reset_token(self, users, email="r@test.com"):
        users.insert({"email": email, "provider": "email", "verified": True,
                      "hashed_password": hash_password(_PASSWORD)})
        token = create_token({"sub": email, "purpose": "reset"})
        users.docs[email]["reset_token"] = token
        return token

    def test_body_reset_sets_password_and_consumes_token(self, client, users):
        token = self._reset_token(users)
        r = client.post("/api/v1/auth/reset-password", json={"token": token, "password": "new-pass-123"})
        assert r.status_code == 200
        assert users.docs["r@test.com"]["reset_token"] is None
        login = client.post("/api/v1/auth/login", json={"email": "r@test.com", "password": "new-pass-123"})
        assert login.status_code == 200

    def test_query_string_credentials_are_rejected(self, client, users):
        token = self._reset_token(users)
        r = client.post(f"/api/v1/auth/reset-password?token={token}&password=new-pass-123")
        assert r.status_code == 422  # body required; the URL never carries secrets
        assert users.docs["r@test.com"]["reset_token"] == token

    @pytest.mark.parametrize("password", ["short", "x" * 73])
    def test_password_rules_enforced(self, client, users, password):
        token = self._reset_token(users)
        r = client.post("/api/v1/auth/reset-password", json={"token": token, "password": password})
        assert r.status_code == 422

    def test_wrong_purpose_token_is_invalid(self, client, users):
        self._reset_token(users)
        bad = create_token({"sub": "r@test.com", "purpose": "verify"})
        r = client.post("/api/v1/auth/reset-password", json={"token": bad, "password": "new-pass-123"})
        assert r.status_code == 400

    def test_register_enforces_minimum_length(self, client):
        r = client.post("/api/v1/auth/register", json={"email": "s@test.com", "password": "short", "name": "S"})
        assert r.status_code == 422
