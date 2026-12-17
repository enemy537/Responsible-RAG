"""The running backend: liveness and the auth gate (no data is written)."""

import httpx


def test_health_is_ok(backend_url):
    body = httpx.get(f"{backend_url}/api/v1/health", timeout=5).json()
    assert body["status"] == "ok"


def test_chat_requires_authentication(backend_url):
    response = httpx.post(f"{backend_url}/api/v1/chat", json={"message": "hello"}, timeout=5)
    assert response.status_code == 401
    assert "request_id" in response.json()


def test_chat_with_a_forged_token_is_rejected(backend_url):
    response = httpx.get(
        f"{backend_url}/api/v1/chat/conversations", headers={"Authorization": "Bearer forged"}, timeout=5
    )
    assert response.status_code == 401
