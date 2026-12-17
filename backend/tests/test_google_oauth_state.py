"""Google sign-in: the account chooser is forced and the OAuth ``state`` is checked."""

from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from responsible_rag.api import create_app
from responsible_rag.api.routes import auth as auth_routes


@pytest.fixture()
def client(ddb, monkeypatch):
    async def exchange(code):
        return {"access_token": "google-access"}

    async def userinfo(token):
        return {"email": "someone@example.org", "name": "Someone", "id": "g-1"}

    monkeypatch.setattr(auth_routes, "exchange_google_code", exchange)
    monkeypatch.setattr(auth_routes, "get_google_user", userinfo)
    with TestClient(create_app(), follow_redirects=False) as test_client:
        yield test_client


def start(client):
    response = client.get("/api/v1/auth/google")
    query = parse_qs(urlparse(response.headers["location"]).query)
    return response, query


def test_login_sends_a_state_kept_in_an_httponly_cookie_and_forces_the_chooser(client):
    response, query = start(client)

    assert response.status_code in (302, 307)
    assert query["prompt"] == ["select_account consent"]
    cookie = response.headers["set-cookie"]
    assert f"oauth_state={query['state'][0]}" in cookie
    assert "HttpOnly" in cookie and "Path=/api/v1/auth/google" in cookie


def test_callback_with_matching_state_signs_in(client):
    _, query = start(client)

    response = client.get("/api/v1/auth/google/callback", params={"code": "c", "state": query["state"][0]})

    assert "/auth/callback?token=" in response.headers["location"]


@pytest.mark.parametrize("state", ["", "forged-state"])
def test_callback_without_the_browsers_state_is_refused(client, state):
    start(client)

    response = client.get("/api/v1/auth/google/callback", params={"code": "c", "state": state})

    assert response.headers["location"].endswith("/login?error=google_auth_failed")


def test_callback_without_the_cookie_is_refused(client):
    _, query = start(client)
    client.cookies.clear()

    response = client.get("/api/v1/auth/google/callback", params={"code": "c", "state": query["state"][0]})

    assert response.headers["location"].endswith("/login?error=google_auth_failed")
