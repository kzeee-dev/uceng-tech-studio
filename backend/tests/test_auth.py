from fastapi import HTTPException
import httpx
import pytest

from backend.app import auth
from backend.app.auth import AuthenticatedUser, get_current_user


def test_missing_authorization_is_rejected():
    with pytest.raises(HTTPException) as exc:
        get_current_user(None)
    assert exc.value.status_code == 401


@pytest.mark.parametrize("header", ["Basic abc", "Bearer", "Bearer    "])
def test_malformed_authorization_is_rejected(header):
    with pytest.raises(HTTPException) as exc:
        get_current_user(header)
    assert exc.value.status_code == 401


def test_supabase_user_response_returns_verified_identity(monkeypatch):
    monkeypatch.setattr(auth.settings, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth.settings, "supabase_anon_key", "public-anon-key")

    class Response:
        status_code = 200
        def json(self):
            return {"id": "550e8400-e29b-41d4-a716-446655440000", "email": "tester@example.com"}

    def fake_get(url, headers, timeout):
        assert url == "https://example.supabase.co/auth/v1/user"
        assert headers["Authorization"] == "Bearer valid-session-token"
        assert headers["apikey"] == "public-anon-key"
        assert timeout == 8.0
        return Response()

    monkeypatch.setattr(auth.httpx, "get", fake_get)
    assert get_current_user("Bearer valid-session-token") == AuthenticatedUser(
        id="550e8400-e29b-41d4-a716-446655440000", email="tester@example.com"
    )


def test_expired_token_is_rejected(monkeypatch):
    monkeypatch.setattr(auth.settings, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth.settings, "supabase_anon_key", "public-anon-key")

    class Response:
        status_code = 401

    monkeypatch.setattr(auth.httpx, "get", lambda *args, **kwargs: Response())
    with pytest.raises(HTTPException) as exc:
        get_current_user("Bearer expired-token")
    assert exc.value.status_code == 401


def test_auth_service_failure_fails_closed(monkeypatch):
    monkeypatch.setattr(auth.settings, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth.settings, "supabase_anon_key", "public-anon-key")

    def unavailable(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(auth.httpx, "get", unavailable)
    with pytest.raises(HTTPException) as exc:
        get_current_user("Bearer token")
    assert exc.value.status_code == 503


def test_missing_supabase_configuration_fails_closed(monkeypatch):
    monkeypatch.setattr(auth.settings, "supabase_url", "")
    monkeypatch.setattr(auth.settings, "supabase_anon_key", "")
    with pytest.raises(HTTPException) as exc:
        get_current_user("Bearer token")
    assert exc.value.status_code == 503
