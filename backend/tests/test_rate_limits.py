from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main
from app.auth import AuthenticatedUser
from app.config import settings


def test_expensive_api_rate_limits_are_persistent_and_isolated_per_account(monkeypatch, tmp_path):
    user_a = str(uuid4())
    user_b = str(uuid4())
    calls = []

    def fake_auth(authorization):
        if authorization == "Bearer rate-a":
            return AuthenticatedUser(id=user_a)
        if authorization == "Bearer rate-b":
            return AuthenticatedUser(id=user_b)
        raise HTTPException(status_code=401, detail="Login diperlukan.")

    monkeypatch.setattr(main, "get_current_user", fake_auth)
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "rate-limit.db"))
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_requests_per_minute", 1)
    monkeypatch.setattr(settings, "ai_requests_per_day", 10)
    monkeypatch.setattr(main, "generate_script", lambda **kwargs: calls.append(kwargs) or "hasil uji")

    payload = {
        "topic": "Uji batas penggunaan AI",
        "content_format": "youtube_short",
        "duration_seconds": 30,
        "tone": "informatif",
    }

    with TestClient(main.app) as client:
        first = client.post("/api/ai/script", headers={"Authorization": "Bearer rate-a"}, json=payload)
        limited = client.post("/api/ai/script", headers={"Authorization": "Bearer rate-a"}, json=payload)
        independent = client.post("/api/ai/script", headers={"Authorization": "Bearer rate-b"}, json=payload)

    assert first.status_code == 200
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1
    assert limited.json()["code"] == "usage_limit_exceeded"
    assert independent.status_code == 200
    assert len(calls) == 2
